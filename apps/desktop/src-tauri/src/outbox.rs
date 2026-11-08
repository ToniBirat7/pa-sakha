//! Captures the pill could not send, kept until Sakha can be reached (ADR 0031).
//!
//! A capture is written here, with the id it will be sent with, before the network is tried:
//! the webview can die and the machine can lose its connection, and what was typed should
//! survive both. The file is sealed with a key that lives in the operating system's credential
//! store, because the store itself holds only a few kilobytes (Windows: 2,560 bytes an entry).
//! Without that key nothing is kept and the pill behaves as it did: an unsent capture stays in
//! the box.

use std::io::Write;
use std::path::{Path, PathBuf};

use aws_lc_rs::aead::{AES_256_GCM, Aad, NONCE_LEN, Nonce, RandomizedNonceKey};
use serde::{Deserialize, Serialize};

pub const KEY_BYTES: usize = 32;

/// One capture as it will be sent: the same id sent twice is one capture (ADR 0030).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct Kept {
    pub id: String,
    pub text: String,
    pub timezone: String,
}

pub struct Outbox {
    path: PathBuf,
    key: [u8; KEY_BYTES],
    /// One change to the file at a time: a capture kept while the minute's flush removes
    /// another must not be lost to the other's write.
    writing: std::sync::Mutex<()>,
}

impl Outbox {
    pub fn new(path: PathBuf, key: [u8; KEY_BYTES]) -> Self {
        Self {
            path,
            key,
            writing: std::sync::Mutex::new(()),
        }
    }

    fn one_at_a_time(&self) -> std::sync::MutexGuard<'_, ()> {
        self.writing
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
    }

    /// What is kept, oldest first. A missing file is nothing kept; so is one that does not
    /// open, which is a file from another key or a damaged one.
    pub fn load(&self) -> Vec<Kept> {
        std::fs::read(&self.path)
            .ok()
            .and_then(|sealed| self.open(&sealed))
            .and_then(|plain| serde_json::from_slice(&plain).ok())
            .unwrap_or_default()
    }

    pub fn add(&self, kept: Kept) -> std::io::Result<()> {
        let _writing = self.one_at_a_time();
        self.set_aside_what_does_not_open()?;
        let mut all = self.load();
        all.push(kept);
        self.save(&all)
    }

    pub fn remove(&self, id: &str) -> std::io::Result<()> {
        let _writing = self.one_at_a_time();
        self.set_aside_what_does_not_open()?;
        let all: Vec<Kept> = self.load().into_iter().filter(|k| k.id != id).collect();
        self.save(&all)
    }

    /// Where a file that did not open is moved to before anything is written in its place.
    pub fn aside(&self) -> PathBuf {
        PathBuf::from(format!("{}.damaged", self.path.display()))
    }

    /// A file that is there and does not open holds captures sealed under another key, or is
    /// damaged. Writing over it destroyed them for good; moved aside, they are still on the
    /// disk if the key comes back. One file is kept aside: a later one replaces it.
    fn set_aside_what_does_not_open(&self) -> std::io::Result<()> {
        let Ok(sealed) = std::fs::read(&self.path) else {
            return Ok(());
        };
        let opens = self
            .open(&sealed)
            .is_some_and(|plain| serde_json::from_slice::<Vec<Kept>>(&plain).is_ok());
        if opens {
            return Ok(());
        }
        std::fs::rename(&self.path, self.aside())
    }

    pub fn clear(&self) -> std::io::Result<()> {
        let _writing = self.one_at_a_time();
        self.save(&[])
    }

    /// Writes a sibling file and renames it over the old one, so a crash never leaves half a
    /// file; with nothing to keep the file goes.
    fn save(&self, all: &[Kept]) -> std::io::Result<()> {
        if all.is_empty() {
            return match std::fs::remove_file(&self.path) {
                Err(error) if error.kind() != std::io::ErrorKind::NotFound => Err(error),
                _ => Ok(()),
            };
        }
        if let Some(dir) = self.path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let sealed = self
            .seal(&serde_json::to_vec(all)?)
            .ok_or_else(|| std::io::Error::other("the kept captures could not be sealed"))?;
        let partial = PathBuf::from(format!("{}.partial", self.path.display()));
        let mut file = std::fs::File::create(&partial)?;
        file.write_all(&sealed)?;
        file.sync_all()?; // on the disk before it takes the old file's name
        std::fs::rename(partial, &self.path)
    }

    /// A fresh nonce, then the ciphertext and its tag.
    fn seal(&self, plain: &[u8]) -> Option<Vec<u8>> {
        let key = RandomizedNonceKey::new(&AES_256_GCM, &self.key).ok()?;
        let mut data = plain.to_vec();
        let nonce = key.seal_in_place_append_tag(Aad::empty(), &mut data).ok()?;
        let mut sealed = nonce.as_ref().to_vec();
        sealed.append(&mut data);
        Some(sealed)
    }

    fn open(&self, sealed: &[u8]) -> Option<Vec<u8>> {
        let (nonce, data) = sealed.split_at_checked(NONCE_LEN)?;
        let key = RandomizedNonceKey::new(&AES_256_GCM, &self.key).ok()?;
        let mut data = data.to_vec();
        let nonce = Nonce::try_assume_unique_for_key(nonce).ok()?;
        let plain = key.open_in_place(nonce, Aad::empty(), &mut data).ok()?;
        Some(plain.to_vec())
    }

    pub fn path(&self) -> &Path {
        &self.path
    }
}

#[cfg(test)]
mod tests {
    use super::{KEY_BYTES, Kept, Outbox};

    fn kept(id: &str, text: &str) -> Kept {
        Kept {
            id: id.into(),
            text: text.into(),
            timezone: "Asia/Kathmandu".into(),
        }
    }

    fn outbox(name: &str, key: u8) -> Outbox {
        let dir = std::env::temp_dir().join(format!("sakha-outbox-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        Outbox::new(dir.join("outbox.bin"), [key; KEY_BYTES])
    }

    #[test]
    fn what_is_kept_comes_back_in_order_and_goes_when_sent() {
        let outbox = outbox("order", 7);
        assert!(outbox.load().is_empty());
        outbox.add(kept("a", "buy milk")).unwrap();
        outbox.add(kept("b", "दूध किन्ने")).unwrap();
        // A new process finds them: nothing is held in memory.
        let again = Outbox::new(outbox.path().to_path_buf(), [7; KEY_BYTES]);
        assert_eq!(
            again.load(),
            vec![kept("a", "buy milk"), kept("b", "दूध किन्ने")]
        );
        again.remove("a").unwrap();
        assert_eq!(again.load(), vec![kept("b", "दूध किन्ने")]);
        again.remove("b").unwrap();
        assert!(!again.path().exists());
        again.remove("b").unwrap(); // removing from nothing is not an error
    }

    #[test]
    fn the_file_does_not_show_the_words_and_opens_only_with_its_key() {
        let outbox = outbox("sealed", 1);
        outbox.add(kept("a", "the rent is 25000")).unwrap();
        let bytes = std::fs::read(outbox.path()).unwrap();
        assert!(!String::from_utf8_lossy(&bytes).contains("rent"));
        let other = Outbox::new(outbox.path().to_path_buf(), [2; KEY_BYTES]);
        assert!(other.load().is_empty());
        // A damaged file is nothing kept, not a crash.
        std::fs::write(outbox.path(), b"short").unwrap();
        assert!(outbox.load().is_empty());
        outbox.clear().unwrap();
        assert!(!outbox.path().exists());
    }

    #[test]
    fn a_file_that_does_not_open_is_moved_aside_not_written_over() {
        // The credential store gave another key this time (or none, and a new one was made):
        // the captures kept under the first key must not be destroyed by the next capture.
        let first = outbox("aside", 3);
        first.add(kept("a", "call the bank")).unwrap();
        let other = Outbox::new(first.path().to_path_buf(), [4; KEY_BYTES]);
        other.add(kept("b", "buy milk")).unwrap();
        assert_eq!(other.load(), vec![kept("b", "buy milk")]);
        let aside = Outbox::new(other.aside(), [3; KEY_BYTES]);
        assert_eq!(aside.load(), vec![kept("a", "call the bank")]);
        // A file that opens is left where it is.
        other.add(kept("c", "pay rent")).unwrap();
        assert_eq!(aside.load(), vec![kept("a", "call the bank")]);
        assert_eq!(other.load().len(), 2);
        // Removing the last one from a file that opens does not set anything aside either.
        other.remove("b").unwrap();
        other.remove("c").unwrap();
        assert!(!other.path().exists() && other.aside().exists());
    }
}
