//! The desktop sign-in and capture against a running API with the fake WorkOS page
//! (services/api/tests/e2e_server.py). Skipped unless PA_SAKHA_E2E_API is set, for example:
//!   PA_SAKHA_E2E_API=http://127.0.0.1:8011 cargo test --test native_flow

use pa_sakha_desktop_lib::{
    api::{Api, ApiError},
    auth,
};
use tokio::net::TcpListener;

#[tokio::test]
async fn sign_in_confirm_and_capture_against_the_api() {
    let Ok(base) = std::env::var("PA_SAKHA_E2E_API") else {
        eprintln!("PA_SAKHA_E2E_API is not set; skipping");
        return;
    };
    let api = Api::new(&base);
    let pkce = auth::pkce();
    let state = auth::state();
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let redirect = format!(
        "http://127.0.0.1:{}/callback",
        listener.local_addr().unwrap().port()
    );
    let consent = api
        .authorize(&redirect, &pkce.challenge, &state)
        .await
        .unwrap();
    let waiting = tokio::spawn({
        let state = state.clone();
        async move { auth::receive_code(listener, &state).await }
    });

    // The "browser": the fake AuthKit page's form, which redirects to our loopback address.
    let page = url::Url::parse(&consent).unwrap();
    let pairs: Vec<(String, String)> = page.query_pairs().into_owned().collect();
    let pick = |key: &str| pairs.iter().find(|(k, _)| k == key).unwrap().1.clone();
    let approve = format!(
        "{}://{}/e2e/approve?{}",
        page.scheme(),
        page.host_str().unwrap().to_owned()
            + &page.port().map(|p| format!(":{p}")).unwrap_or_default(),
        url::form_urlencoded::Serializer::new(String::new())
            .append_pair("email", "desktop@example.com")
            .append_pair("redirect_uri", &pick("redirect_uri"))
            .append_pair("state", &pick("state"))
            .finish()
    );
    let landed = reqwest::get(approve).await.unwrap();
    assert!(
        landed.status().is_success(),
        "the loopback page answered {}",
        landed.status()
    );

    let code = waiting.await.unwrap().unwrap();
    let tokens = api.token(&code, &pkce.verifier, None).await.unwrap();
    assert!(tokens.device_id.is_some());
    // ts-core's NOTICE_VERSION, which the server asks for (pa_sakha_core.db.accounts).
    api.confirm_adult(&tokens.access_token, 2).await.unwrap();
    assert!(api.adult(&tokens.access_token).await.unwrap());
    let id = auth::client_id();
    let dump = api
        .dump(
            &tokens.access_token,
            "Call the bank tomorrow.",
            "Asia/Kathmandu",
            &id,
        )
        .await
        .unwrap();
    assert_eq!(
        (dump.status.as_str(), dump.message.as_str()),
        ("queued", "Got it.")
    );
    // Sent again with its id (a retry after no answer), it is the same capture.
    let again = api
        .dump(
            &tokens.access_token,
            "Call the bank tomorrow.",
            "Asia/Kathmandu",
            &id,
        )
        .await
        .unwrap();
    assert_eq!(again.id, dump.id);
    let stored = api
        .upload(
            &tokens.access_token,
            "plan.txt",
            b"Idea: a podcast about local food.".to_vec(),
            "text/plain",
            true,
            "Asia/Kathmandu",
        )
        .await
        .unwrap();
    assert_eq!(
        (stored.pages, stored.status.as_str(), stored.queued),
        (1, "extracted", true)
    );

    // A card of facts (C1): a fact held back as unsure, the evening run on the test server,
    // the card read and answered as the pill does.
    let access = &tokens.access_token;
    let id = auth::client_id();
    let maybe = "Maybe: Dai, birthday: Kartik 4.";
    api.dump(access, maybe, "Asia/Kathmandu", &id)
        .await
        .unwrap();
    let inbox = format!("{base}/v1/inbox");
    let http = reqwest::Client::new();
    for _ in 0..50 {
        let waiting: serde_json::Value = http
            .get(&inbox)
            .bearer_auth(access)
            .send()
            .await
            .unwrap()
            .json()
            .await
            .unwrap();
        if waiting["to_confirm"]
            .as_array()
            .is_some_and(|a| !a.is_empty())
        {
            break;
        }
        tokio::time::sleep(std::time::Duration::from_millis(200)).await;
    }
    let settings = serde_json::json!({ "timezone": "Asia/Kathmandu" });
    let put = http
        .put(format!("{base}/v1/me/settings"))
        .bearer_auth(access);
    assert!(
        put.json(&settings)
            .send()
            .await
            .unwrap()
            .status()
            .is_success()
    );
    let evening = format!("{base}/e2e/rituals/evening?email=desktop%40example.com");
    assert!(
        http.post(evening)
            .send()
            .await
            .unwrap()
            .status()
            .is_success()
    );
    // The dump raised the card of facts itself (report 53 section 4); the evening raises no
    // second one for the same fact.
    let asked = api.questions(access).await.unwrap();
    assert_eq!(asked.iter().filter(|q| q.confirms).count(), 1, "{asked:?}");
    let card = asked
        .iter()
        .find(|q| q.confirms)
        .expect("the card of facts");
    assert_eq!(card.options, ["Dai: birthday Kartik 4"]);
    api.answer(
        access,
        &card.id,
        &card.options,
        None,
        false,
        "Asia/Kathmandu",
    )
    .await
    .unwrap();
    assert!(api.questions(access).await.unwrap().is_empty());
    // Answered, it is no longer there to put off.
    let gone = api.later(access, &card.id).await;
    assert!(matches!(gone, Err(ApiError::Status(404))), "{gone:?}");

    let renewed = api.refresh(&tokens.refresh_token).await.unwrap();
    assert_ne!(renewed.refresh_token, tokens.refresh_token);
}
