//! The few API calls the pill makes, with bearer tokens it keeps out of the webview.

use serde::{Deserialize, Serialize};

pub const PLATFORM: &str = if cfg!(target_os = "windows") {
    "windows"
} else if cfg!(target_os = "macos") {
    "macos"
} else {
    "linux"
};

#[derive(Debug, thiserror::Error)]
pub enum ApiError {
    #[error("signed out")]
    Unauthorized,
    #[error("Sakha is unreachable: {0}")]
    Network(String),
    #[error("Sakha refused the request ({0})")]
    Status(u16),
}

impl From<reqwest::Error> for ApiError {
    fn from(error: reqwest::Error) -> Self {
        // The message names the host at most; request bodies never reach it.
        ApiError::Network(error.without_url().to_string())
    }
}

#[derive(Debug, Clone, Deserialize)]
pub struct Tokens {
    pub access_token: String,
    pub refresh_token: String,
    #[serde(default)]
    pub device_id: Option<String>,
    #[serde(default)]
    pub adult_confirmed: bool,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Dump {
    pub id: String,
    pub status: String,
    pub message: String,
}

#[derive(Debug, Deserialize)]
struct Authorized {
    url: String,
}

#[derive(Debug, Deserialize)]
struct Me {
    adult_confirmed: bool,
}

pub struct Api {
    base: String,
    http: reqwest::Client,
}

impl Api {
    pub fn new(base: &str) -> Self {
        let http = reqwest::Client::builder()
            .timeout(std::time::Duration::from_secs(20))
            .build()
            .expect("an HTTP client with default settings");
        Self {
            base: base.trim_end_matches('/').to_string(),
            http,
        }
    }

    fn url(&self, path: &str) -> String {
        format!("{}{path}", self.base)
    }

    async fn json<T: for<'de> Deserialize<'de>>(
        response: reqwest::Response,
    ) -> Result<T, ApiError> {
        match response.status().as_u16() {
            200..=299 => Ok(response.json().await?),
            401 => Err(ApiError::Unauthorized),
            code => Err(ApiError::Status(code)),
        }
    }

    pub async fn authorize(
        &self,
        redirect_uri: &str,
        challenge: &str,
        state: &str,
    ) -> Result<String, ApiError> {
        let body = serde_json::json!({
            "platform": PLATFORM,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "state": state,
        });
        let response = self
            .http
            .post(self.url("/v1/auth/native/authorize"))
            .json(&body)
            .send()
            .await?;
        Ok(Self::json::<Authorized>(response).await?.url)
    }

    pub async fn token(
        &self,
        code: &str,
        verifier: &str,
        device_id: Option<&str>,
    ) -> Result<Tokens, ApiError> {
        let body = serde_json::json!({
            "platform": PLATFORM,
            "code": code,
            "code_verifier": verifier,
            "device_id": device_id,
        });
        let response = self
            .http
            .post(self.url("/v1/auth/native/token"))
            .json(&body)
            .send()
            .await?;
        Self::json(response).await
    }

    pub async fn refresh(&self, refresh_token: &str) -> Result<Tokens, ApiError> {
        let body = serde_json::json!({ "refresh_token": refresh_token });
        let response = self
            .http
            .post(self.url("/v1/auth/native/refresh"))
            .json(&body)
            .send()
            .await?;
        Self::json(response).await
    }

    pub async fn adult(&self, access: &str) -> Result<bool, ApiError> {
        let response = self
            .http
            .get(self.url("/v1/me"))
            .bearer_auth(access)
            .send()
            .await?;
        Ok(Self::json::<Me>(response).await?.adult_confirmed)
    }

    pub async fn confirm_adult(&self, access: &str) -> Result<(), ApiError> {
        let response = self
            .http
            .post(self.url("/v1/me/adult-confirmation"))
            .bearer_auth(access)
            .send()
            .await?;
        match response.status().as_u16() {
            200..=299 => Ok(()),
            401 => Err(ApiError::Unauthorized),
            code => Err(ApiError::Status(code)),
        }
    }

    pub async fn dump(&self, access: &str, text: &str, timezone: &str) -> Result<Dump, ApiError> {
        let body = serde_json::json!({ "text": text, "timezone": timezone, "source": "desktop" });
        let response = self
            .http
            .post(self.url("/v1/dumps"))
            .bearer_auth(access)
            .json(&body)
            .send()
            .await?;
        Self::json(response).await
    }

    pub async fn sign_out(&self, access: &str) {
        let _ = self
            .http
            .post(self.url("/v1/auth/logout"))
            .bearer_auth(access)
            .send()
            .await;
    }
}
