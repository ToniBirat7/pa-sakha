//! The few API calls the pill makes, with bearer tokens it keeps out of the webview.

use std::time::Duration;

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

/// A file kept by Sakha (ADR 0025): the user's own is sorted like a dump.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Stored {
    pub id: String,
    pub pages: u32,
    pub status: String,
    pub queued: bool,
}

/// The file types v1 keeps, by extension: PDF with a text layer, Word, plain text,
/// Markdown, and the pictures the API cleans and reads afterwards (JPEG, PNG, WebP).
pub fn document_type(name: &str) -> Option<&'static str> {
    let ext = name.rsplit_once('.')?.1.to_ascii_lowercase();
    match ext.as_str() {
        "pdf" => Some("application/pdf"),
        "docx" => Some("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        "txt" => Some("text/plain"),
        "md" => Some("text/markdown"),
        "jpg" | "jpeg" => Some("image/jpeg"),
        "png" => Some("image/png"),
        "webp" => Some("image/webp"),
        _ => None,
    }
}

/// A question Sakha asked instead of guessing (ADR 0028), as the inbox gives it: one put off
/// with "Not now" is left out until it comes back.
#[derive(Debug, Clone, PartialEq, Deserialize, Serialize)]
pub struct Question {
    pub id: String,
    pub header: String,
    pub question: String,
    pub options: Vec<String>,
    pub multi: bool,
    pub tainted: bool,
    #[serde(default)]
    pub confirms: bool,
}

#[derive(Debug, Deserialize)]
struct Inbox {
    questions: Vec<Question>,
}

#[derive(Debug, Deserialize)]
struct PutOff {
    until: String,
}

#[derive(Debug, Deserialize)]
struct Authorized {
    url: String,
}

#[derive(Debug, Deserialize)]
struct Me {
    adult_confirmed: bool,
}

/// How long one request may take, and how long a file may: 10 MB on a slow line is not
/// through in the time that fits everything else (report 29, D9).
const REQUEST_LIMIT: Duration = Duration::from_secs(20);
const UPLOAD_LIMIT: Duration = Duration::from_secs(180);
const CONNECT_LIMIT: Duration = Duration::from_secs(10);
/// An answer is the person's next message, so its reply is a turn (up to 180 s,
/// `chat.TURN_DEADLINE`); the evening's card of facts starts none and comes back at once.
const ANSWER_LIMIT: Duration = Duration::from_secs(200);

pub struct Api {
    base: String,
    http: reqwest::Client,
    upload_limit: Duration,
}

impl Api {
    pub fn new(base: &str) -> Self {
        Self::with_limits(base, REQUEST_LIMIT, UPLOAD_LIMIT)
    }

    pub fn with_limits(base: &str, request: Duration, upload: Duration) -> Self {
        let http = reqwest::Client::builder()
            .connect_timeout(CONNECT_LIMIT.min(request))
            .timeout(request)
            .build()
            .expect("an HTTP client with default settings");
        Self {
            base: base.trim_end_matches('/').to_string(),
            http,
            upload_limit: upload,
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

    fn done(response: reqwest::Response) -> Result<(), ApiError> {
        match response.status().as_u16() {
            200..=299 => Ok(()),
            401 => Err(ApiError::Unauthorized),
            code => Err(ApiError::Status(code)),
        }
    }

    /// The 18+ confirmation with the version of the notice of who reads what the person was
    /// shown and accepted (ADR 0039); the API answers 409 when its notice is newer.
    pub async fn confirm_adult(&self, access: &str, notice_version: u32) -> Result<(), ApiError> {
        let body = serde_json::json!({ "notice_version": notice_version });
        let response = self
            .http
            .post(self.url("/v1/me/adult-confirmation"))
            .bearer_auth(access)
            .json(&body)
            .send()
            .await?;
        Self::done(response)
    }

    pub async fn questions(&self, access: &str) -> Result<Vec<Question>, ApiError> {
        let response = self
            .http
            .get(self.url("/v1/inbox"))
            .bearer_auth(access)
            .send()
            .await?;
        Ok(Self::json::<Inbox>(response).await?.questions)
    }

    /// The answer is the person's next message, so the API runs its reply turn before it
    /// returns (up to `ANSWER_LIMIT`); the pill keeps its capture box free meanwhile, and the
    /// reply is read in chat.
    pub async fn answer(
        &self,
        access: &str,
        id: &str,
        chosen: &[String],
        other: Option<&str>,
        skip: bool,
        timezone: &str,
    ) -> Result<(), ApiError> {
        let body = serde_json::json!({
            "answers": [{ "id": id, "chosen": chosen, "other": other, "skip": skip }],
            "timezone": timezone,
        });
        let response = self
            .http
            .post(self.url("/v1/questions/answers"))
            .timeout(ANSWER_LIMIT)
            .bearer_auth(access)
            .json(&body)
            .send()
            .await?;
        Self::done(response)
    }

    /// "Not now" (A-60): the question leaves the inbox until the returned time.
    pub async fn later(&self, access: &str, id: &str) -> Result<String, ApiError> {
        let body = serde_json::json!({ "kind": "question", "id": id });
        let response = self
            .http
            .post(self.url("/v1/inbox/later"))
            .bearer_auth(access)
            .json(&body)
            .send()
            .await?;
        Ok(Self::json::<PutOff>(response).await?.until)
    }

    /// `id` is made by the caller for this capture; the same id sent again is the same capture.
    pub async fn dump(
        &self,
        access: &str,
        text: &str,
        timezone: &str,
        id: &str,
    ) -> Result<Dump, ApiError> {
        let body = serde_json::json!({
            "text": text, "timezone": timezone, "source": "desktop", "id": id
        });
        let response = self
            .http
            .post(self.url("/v1/dumps"))
            .bearer_auth(access)
            .json(&body)
            .send()
            .await?;
        Self::json(response).await
    }

    pub async fn upload(
        &self,
        access: &str,
        name: &str,
        bytes: Vec<u8>,
        mime: &str,
        mine: bool,
        timezone: &str,
    ) -> Result<Stored, ApiError> {
        let part = reqwest::multipart::Part::bytes(bytes)
            .file_name(name.to_string())
            .mime_str(mime)?;
        let form = reqwest::multipart::Form::new()
            .part("file", part)
            .text("mine", mine.to_string())
            .text("timezone", timezone.to_string());
        let response = self
            .http
            .post(self.url("/v1/documents"))
            .timeout(self.upload_limit)
            .bearer_auth(access)
            .multipart(form)
            .send()
            .await?;
        Self::json(response).await
    }

    pub async fn sign_out(&self, access: &str) -> Result<(), ApiError> {
        let response = self
            .http
            .post(self.url("/v1/auth/logout"))
            .bearer_auth(access)
            .send()
            .await?;
        Self::done(response)
    }
}

#[cfg(test)]
mod tests {
    use std::time::{Duration, Instant};

    use super::{Api, document_type};

    #[tokio::test]
    async fn a_file_is_given_longer_than_other_requests_and_neither_waits_for_ever() {
        // An API that takes the connection and never answers.
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let base = format!("http://{}", listener.local_addr().unwrap());
        tokio::spawn(async move {
            let mut held = Vec::new();
            while let Ok((stream, _)) = listener.accept().await {
                held.push(stream);
            }
        });
        let api = Api::with_limits(
            &base,
            Duration::from_millis(200),
            Duration::from_millis(700),
        );

        let started = Instant::now();
        assert!(api.dump("token", "milk", "UTC", "id-1").await.is_err());
        let capture = started.elapsed();
        assert!(capture >= Duration::from_millis(200) && capture < Duration::from_millis(600));

        let started = Instant::now();
        let sent = api.upload(
            "token",
            "a.txt",
            b"words".to_vec(),
            "text/plain",
            true,
            "UTC",
        );
        assert!(sent.await.is_err());
        let file = started.elapsed();
        assert!(file >= Duration::from_millis(700) && file < Duration::from_secs(3));
    }

    #[test]
    fn only_the_types_v1_reads_are_sent() {
        assert_eq!(document_type("Plan.PDF"), Some("application/pdf"));
        assert_eq!(document_type("notes.md"), Some("text/markdown"));
        assert!(document_type("letter.docx").is_some_and(|t| t.contains("wordprocessingml")));
        assert_eq!(document_type("Bill.JPG"), Some("image/jpeg"));
        assert_eq!(document_type("scan.webp"), Some("image/webp"));
        assert_eq!(document_type("photo.heic"), None);
        assert_eq!(document_type("no-extension"), None);
    }
}
