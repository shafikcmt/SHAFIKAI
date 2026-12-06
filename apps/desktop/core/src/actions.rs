//! The ONLY things this app will ever do on the PC. Mirrors apps/api/agents/device_actions.py.
//! There is no shell, no arbitrary path/URL, no command string: unknown input is an error.

use serde_json::Value;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum App {
    Notepad,
    Calculator,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Media {
    PlayPause,
    Next,
    Previous,
    VolumeUp,
    VolumeDown,
    Mute,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DeviceAction {
    OpenApp(App),
    Media(Media),
}

impl DeviceAction {
    pub fn parse(action: &str, target: &str) -> Result<Self, String> {
        match (action, target) {
            ("open_app", "notepad") => Ok(Self::OpenApp(App::Notepad)),
            ("open_app", "calculator") => Ok(Self::OpenApp(App::Calculator)),
            ("media", "play_pause") => Ok(Self::Media(Media::PlayPause)),
            ("media", "next") => Ok(Self::Media(Media::Next)),
            ("media", "previous") => Ok(Self::Media(Media::Previous)),
            ("media", "volume_up") => Ok(Self::Media(Media::VolumeUp)),
            ("media", "volume_down") => Ok(Self::Media(Media::VolumeDown)),
            ("media", "mute") => Ok(Self::Media(Media::Mute)),
            _ => Err("that action is not allowed".into()),
        }
    }

    /// Parse the server's approval `args`: exactly `{action, target}` as strings, nothing else.
    pub fn from_args(args: &Value) -> Result<Self, String> {
        let obj = args.as_object().ok_or("args must be an object")?;
        if obj.len() != 2 {
            return Err("args must be exactly action and target".into());
        }
        let get = |k: &str| obj.get(k).and_then(Value::as_str).ok_or(format!("missing {k}"));
        Self::parse(get("action")?, get("target")?)
    }

    /// Text shown in the native confirmation dialog.
    pub fn describe(&self) -> &'static str {
        match self {
            Self::OpenApp(App::Notepad) => "Open Notepad",
            Self::OpenApp(App::Calculator) => "Open Calculator",
            Self::Media(Media::PlayPause) => "Play/pause media",
            Self::Media(Media::Next) => "Skip to the next track",
            Self::Media(Media::Previous) => "Go to the previous track",
            Self::Media(Media::VolumeUp) => "Turn the volume up",
            Self::Media(Media::VolumeDown) => "Turn the volume down",
            Self::Media(Media::Mute) => "Mute/unmute the volume",
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn every_allowed_pair_parses() {
        for (a, t) in [
            ("open_app", "notepad"),
            ("open_app", "calculator"),
            ("media", "play_pause"),
            ("media", "next"),
            ("media", "previous"),
            ("media", "volume_up"),
            ("media", "volume_down"),
            ("media", "mute"),
        ] {
            let act = DeviceAction::parse(a, t).unwrap();
            assert!(!act.describe().is_empty());
        }
    }

    #[test]
    fn everything_else_is_refused() {
        for (a, t) in [
            ("open_app", "cmd.exe"),
            ("open_app", "notepad.exe"),
            ("open_app", "Notepad"),
            ("open_app", "notepad; calc"),
            ("open_app", "C:\\Windows\\System32\\cmd.exe"),
            ("open_app", ""),
            ("shell", "dir"),
            ("media", "open_app"),
            ("", ""),
        ] {
            assert!(DeviceAction::parse(a, t).is_err(), "{a}/{t} must be refused");
        }
    }

    #[test]
    fn args_must_be_exactly_action_and_target_strings() {
        assert_eq!(
            DeviceAction::from_args(&json!({"action": "media", "target": "mute"})),
            Ok(DeviceAction::Media(Media::Mute))
        );
        for bad in [
            json!({"action": "media", "target": "mute", "extra": "x"}),
            json!({"action": "media"}),
            json!({"action": 1, "target": 2}),
            json!(["media", "mute"]),
            json!("media mute"),
            json!(null),
        ] {
            assert!(DeviceAction::from_args(&bad).is_err());
        }
    }
}
