//! The pill's own settings (not secrets): the capture shortcut the user picked. Kept as JSON in
//! the app's config directory; a missing or unreadable file means the defaults.

use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};
use tauri_plugin_global_shortcut::{Code, Modifiers, Shortcut};

/// Tentative default: M4 picks the shipping default by testing against common app and system
/// shortcuts (vision, Surfaces); users change it from the tray.
pub const DEFAULT_HOTKEY: &str = "Ctrl+Alt+Space";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub hotkey: String,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            hotkey: DEFAULT_HOTKEY.into(),
        }
    }
}

impl Settings {
    pub fn load(path: &Path) -> Self {
        std::fs::read_to_string(path)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default()
    }

    /// Writes a sibling file and renames it over the old one, so a crash never leaves half a file.
    pub fn save(&self, path: &Path) -> std::io::Result<()> {
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let partial = PathBuf::from(format!("{}.partial", path.display()));
        std::fs::write(&partial, serde_json::to_vec_pretty(self)?)?;
        std::fs::rename(partial, path)
    }
}

/// A shortcut the user can have, with the label the app shows for it (`Ctrl+Shift+K`).
/// It needs Ctrl, Alt or Super: a lone key or Shift+key would fire while typing.
pub fn parse_hotkey(accelerator: &str) -> Result<(Shortcut, String), String> {
    let shortcut: Shortcut = accelerator
        .parse()
        .map_err(|_| format!("{accelerator} is not a shortcut Sakha understands."))?;
    if !shortcut
        .mods
        .intersects(Modifiers::CONTROL | Modifiers::ALT | Modifiers::SUPER)
    {
        return Err(
            "Use Ctrl, Alt or the Windows key with it, so typing never opens Sakha.".into(),
        );
    }
    Ok((shortcut, label(&shortcut)))
}

fn label(shortcut: &Shortcut) -> String {
    let mut parts: Vec<String> = [
        (Modifiers::CONTROL, "Ctrl"),
        (Modifiers::ALT, "Alt"),
        (Modifiers::SHIFT, "Shift"),
        (Modifiers::SUPER, "Super"),
    ]
    .into_iter()
    .filter(|(modifier, _)| shortcut.mods.contains(*modifier))
    .map(|(_, name)| name.to_string())
    .collect();
    let key = match shortcut.key {
        Code::Space => "Space".to_string(),
        other => {
            let code = other.to_string();
            code.strip_prefix("Key")
                .or_else(|| code.strip_prefix("Digit"))
                .map(str::to_string)
                .unwrap_or(code)
        }
    };
    parts.push(key);
    parts.join("+")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shortcuts_parse_to_a_stable_label_that_parses_back() {
        for (given, shown) in [
            ("Ctrl+Alt+Space", "Ctrl+Alt+Space"),
            ("alt+shift+k", "Alt+Shift+K"),
            ("Super+Digit1", "Super+1"),
            ("CmdOrCtrl+BracketLeft", "Ctrl+BracketLeft"),
            ("Shift+Control+F5", "Ctrl+Shift+F5"),
        ] {
            let (shortcut, label) = parse_hotkey(given).unwrap();
            assert_eq!(label, shown, "{given}");
            assert_eq!(parse_hotkey(&label).unwrap().0, shortcut, "{given}");
        }
    }

    #[test]
    fn shortcuts_that_would_fire_while_typing_are_refused() {
        assert!(parse_hotkey("K").is_err());
        assert!(parse_hotkey("Shift+K").is_err());
        assert!(parse_hotkey("Ctrl+").is_err());
        assert!(parse_hotkey("Ctrl+NotAKey").is_err());
    }

    #[test]
    fn settings_round_trip_and_fall_back_to_defaults() {
        let dir = std::env::temp_dir().join(format!("pa-sakha-settings-{}", std::process::id()));
        let path = dir.join("settings.json");
        assert_eq!(Settings::load(&path), Settings::default());
        let picked = Settings {
            hotkey: "Alt+Shift+K".into(),
        };
        picked.save(&path).unwrap();
        assert_eq!(Settings::load(&path), picked);
        std::fs::write(&path, "{ not json").unwrap();
        assert_eq!(Settings::load(&path), Settings::default());
        std::fs::remove_dir_all(dir).unwrap();
    }
}
