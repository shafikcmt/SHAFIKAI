//! Executes an already-validated, already-user-approved action. Only called from `handle_approval`
//! after the native confirmation dialog. No shell: fixed executables and fixed virtual keys.

use shafik_desktop_core::actions::DeviceAction;

#[cfg(windows)]
pub fn run(action: DeviceAction) -> Result<(), String> {
    use shafik_desktop_core::actions::{App, Media};
    use std::process::Command;
    use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
        SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP, VK_MEDIA_NEXT_TRACK,
        VK_MEDIA_PLAY_PAUSE, VK_MEDIA_PREV_TRACK, VK_VOLUME_DOWN, VK_VOLUME_MUTE, VK_VOLUME_UP,
    };

    fn key(vk: u16, flags: u32) -> INPUT {
        INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT { wVk: vk, wScan: 0, dwFlags: flags, time: 0, dwExtraInfo: 0 },
            },
        }
    }

    match action {
        DeviceAction::OpenApp(App::Notepad) => {
            Command::new("notepad.exe").spawn().map(|_| ()).map_err(|e| e.to_string())
        }
        DeviceAction::OpenApp(App::Calculator) => {
            Command::new("calc.exe").spawn().map(|_| ()).map_err(|e| e.to_string())
        }
        DeviceAction::Media(m) => {
            let vk = match m {
                Media::PlayPause => VK_MEDIA_PLAY_PAUSE,
                Media::Next => VK_MEDIA_NEXT_TRACK,
                Media::Previous => VK_MEDIA_PREV_TRACK,
                Media::VolumeUp => VK_VOLUME_UP,
                Media::VolumeDown => VK_VOLUME_DOWN,
                Media::Mute => VK_VOLUME_MUTE,
            };
            let inputs = [key(vk, 0), key(vk, KEYEVENTF_KEYUP)];
            // SAFETY: `inputs` is a valid array of two INPUT structs and the size argument matches.
            let sent = unsafe { SendInput(2, inputs.as_ptr(), std::mem::size_of::<INPUT>() as i32) };
            if sent == 2 { Ok(()) } else { Err("the system rejected the key press".into()) }
        }
    }
}

#[cfg(not(windows))]
pub fn run(_action: DeviceAction) -> Result<(), String> {
    Err("local actions are only supported on Windows".into())
}
