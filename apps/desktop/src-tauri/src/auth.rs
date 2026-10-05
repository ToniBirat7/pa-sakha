//! Native sign-in (ADR 0019, RFC 8252): the system browser, PKCE, and a one-shot loopback
//! listener on 127.0.0.1 that receives the authorization code. The API brokers the exchange,
//! so this app never holds a WorkOS secret.

use std::time::Duration;

use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use rand::Rng;
use sha2::{Digest, Sha256};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpListener;
use tokio::sync::Notify;
use url::Url;

/// How long a connection to the loopback listener has to say something. Connections are
/// taken one at a time, so one that says nothing would keep the browser's callback waiting.
const SPEAK_WITHIN: Duration = Duration::from_secs(5);

#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum CallbackError {
    #[error("not a sign-in callback")]
    NotACallback,
    #[error("sign-in was cancelled or refused")]
    Refused,
    #[error("the sign-in did not come from this app (state mismatch)")]
    WrongState,
}

pub struct Pkce {
    pub verifier: String,
    pub challenge: String,
}

fn random_token(bytes: usize) -> String {
    let mut buffer = vec![0u8; bytes];
    rand::rng().fill_bytes(&mut buffer);
    URL_SAFE_NO_PAD.encode(buffer)
}

/// An id for one capture, made before it is sent (ADR 0030): sent again after a dropped
/// connection, the API returns the first arrival and stores nothing twice. A random
/// (version 4) UUID.
pub fn client_id() -> String {
    let mut b = [0u8; 16];
    rand::rng().fill_bytes(&mut b);
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    let hex: String = b.iter().map(|byte| format!("{byte:02x}")).collect();
    format!(
        "{}-{}-{}-{}-{}",
        &hex[0..8],
        &hex[8..12],
        &hex[12..16],
        &hex[16..20],
        &hex[20..32]
    )
}

/// RFC 7636: a verifier of 86 URL-safe characters and its S256 challenge.
pub fn pkce() -> Pkce {
    let verifier = random_token(64);
    let challenge = URL_SAFE_NO_PAD.encode(Sha256::digest(verifier.as_bytes()));
    Pkce {
        verifier,
        challenge,
    }
}

/// An unguessable `state`, checked when the browser comes back.
pub fn state() -> String {
    random_token(32)
}

/// The code from the callback's request line, `GET /callback?code=..&state=.. HTTP/1.1`.
pub fn parse_callback(request_line: &str, expected_state: &str) -> Result<String, CallbackError> {
    let target = request_line
        .strip_prefix("GET ")
        .and_then(|rest| rest.split(' ').next())
        .ok_or(CallbackError::NotACallback)?;
    let url = Url::parse(&format!("http://127.0.0.1{target}"))
        .map_err(|_| CallbackError::NotACallback)?;
    if url.path() != "/callback" {
        return Err(CallbackError::NotACallback);
    }
    let value = |key: &str| {
        url.query_pairs()
            .find(|(k, _)| k == key)
            .map(|(_, v)| v.into_owned())
    };
    if value("state").as_deref() != Some(expected_state) {
        return Err(CallbackError::WrongState);
    }
    value("code")
        .filter(|code| !code.is_empty())
        .ok_or(CallbackError::Refused)
}

/// Waits for the browser's one request, answers it with a page to close, and returns the code.
/// Requests for anything else (a favicon) are answered and ignored.
pub async fn receive_code(
    listener: TcpListener,
    expected_state: &str,
) -> Result<String, CallbackError> {
    loop {
        let Ok((mut stream, _)) = listener.accept().await else {
            return Err(CallbackError::NotACallback);
        };
        let mut buffer = vec![0u8; 8192];
        let read = tokio::time::timeout(SPEAK_WITHIN, stream.read(&mut buffer))
            .await
            .ok()
            .and_then(Result::ok)
            .unwrap_or(0);
        let request = String::from_utf8_lossy(&buffer[..read]);
        let line = request.lines().next().unwrap_or_default();
        let result = parse_callback(line, expected_state);
        let body = match &result {
            Ok(_) => "Signed in to Sakha. You can close this tab.",
            Err(CallbackError::NotACallback) => "",
            Err(_) => "Sakha could not sign you in. Close this tab and try again.",
        };
        let status = if body.is_empty() {
            "404 Not Found"
        } else {
            "200 OK"
        };
        let page = format!(
            "HTTP/1.1 {status}\r\ncontent-type: text/html; charset=utf-8\r\ncontent-length: {}\r\n\
             connection: close\r\n\r\n{body}",
            body.len()
        );
        let _ = stream.write_all(page.as_bytes()).await;
        if result != Err(CallbackError::NotACallback) {
            return result;
        }
    }
}

/// Why a sign-in that was started ended without a code.
#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum WaitError {
    #[error("Sign-in timed out. Try again.")]
    TimedOut,
    #[error("Sign-in was cancelled.")]
    Cancelled,
    #[error("{0}")]
    Callback(#[from] CallbackError),
}

/// Waits for the browser to come back, for `limit` at most, or until `cancel` is notified:
/// a person who closed the browser tab is not left with a button that says "waiting" for
/// five minutes (report 29, D9).
pub async fn wait_for_code(
    listener: TcpListener,
    expected_state: &str,
    limit: Duration,
    cancel: &Notify,
) -> Result<String, WaitError> {
    tokio::select! {
        code = tokio::time::timeout(limit, receive_code(listener, expected_state)) => {
            Ok(code.map_err(|_| WaitError::TimedOut)??)
        }
        () = cancel.notified() => Err(WaitError::Cancelled),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn client_ids_are_uuids_and_differ() {
        let (a, b) = (client_id(), client_id());
        assert_ne!(a, b);
        let parts: Vec<&str> = a.split('-').collect();
        assert_eq!(
            parts.iter().map(|p| p.len()).collect::<Vec<_>>(),
            [8, 4, 4, 4, 12]
        );
        assert!(parts[2].starts_with('4') && "89ab".contains(&parts[3][..1]));
        assert!(a.chars().all(|c| c == '-' || c.is_ascii_hexdigit()));
    }

    #[test]
    fn pkce_is_rfc_7636_s256() {
        let pair = pkce();
        assert_eq!(pair.verifier.len(), 86);
        assert!(
            pair.verifier
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
        );
        let expected = URL_SAFE_NO_PAD.encode(Sha256::digest(pair.verifier.as_bytes()));
        assert_eq!(pair.challenge, expected);
        assert_eq!(pair.challenge.len(), 43);
        assert_ne!(pkce().verifier, pair.verifier);
    }

    #[test]
    fn the_callback_gives_its_code_only_with_our_state() {
        let ok = parse_callback("GET /callback?code=abc&state=s1 HTTP/1.1", "s1");
        assert_eq!(ok, Ok("abc".to_string()));
        let forged = parse_callback("GET /callback?code=abc&state=evil HTTP/1.1", "s1");
        assert_eq!(forged, Err(CallbackError::WrongState));
        let refused = parse_callback("GET /callback?error=access_denied&state=s1 HTTP/1.1", "s1");
        assert_eq!(refused, Err(CallbackError::Refused));
        let other = parse_callback("GET /favicon.ico HTTP/1.1", "s1");
        assert_eq!(other, Err(CallbackError::NotACallback));
        assert_eq!(
            parse_callback("POST /callback HTTP/1.1", "s1"),
            Err(CallbackError::NotACallback)
        );
    }

    #[tokio::test]
    async fn the_loopback_listener_returns_the_code_and_ignores_other_requests() {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let port = listener.local_addr().unwrap().port();
        let server = tokio::spawn(async move { receive_code(listener, "s1").await });
        for path in ["/favicon.ico", "/callback?code=xyz&state=s1"] {
            let mut stream = tokio::net::TcpStream::connect(("127.0.0.1", port))
                .await
                .unwrap();
            stream
                .write_all(format!("GET {path} HTTP/1.1\r\nhost: x\r\n\r\n").as_bytes())
                .await
                .unwrap();
            let mut reply = String::new();
            stream.read_to_string(&mut reply).await.unwrap();
            assert!(reply.starts_with("HTTP/1.1"));
        }
        assert_eq!(server.await.unwrap(), Ok("xyz".to_string()));
    }

    #[tokio::test(start_paused = true)]
    async fn a_connection_that_says_nothing_does_not_keep_the_callback_out() {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let port = listener.local_addr().unwrap().port();
        let server = tokio::spawn(async move { receive_code(listener, "s1").await });
        let silent = tokio::net::TcpStream::connect(("127.0.0.1", port))
            .await
            .unwrap();
        let mut stream = tokio::net::TcpStream::connect(("127.0.0.1", port))
            .await
            .unwrap();
        stream
            .write_all(b"GET /callback?code=xyz&state=s1 HTTP/1.1\r\nhost: x\r\n\r\n")
            .await
            .unwrap();
        assert_eq!(server.await.unwrap(), Ok("xyz".to_string()));
        drop(silent);
    }

    #[tokio::test(start_paused = true)]
    async fn a_sign_in_can_be_cancelled_and_does_not_wait_for_ever() {
        let cancel = std::sync::Arc::new(Notify::new());
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let (waits, stop) = (Duration::from_secs(300), std::sync::Arc::clone(&cancel));
        let waiting =
            tokio::spawn(async move { wait_for_code(listener, "s1", waits, &stop).await });
        tokio::time::sleep(Duration::from_secs(1)).await;
        cancel.notify_waiters();
        assert_eq!(waiting.await.unwrap(), Err(WaitError::Cancelled));

        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let nobody = wait_for_code(listener, "s1", waits, &cancel).await;
        assert_eq!(nobody, Err(WaitError::TimedOut));
    }
}
