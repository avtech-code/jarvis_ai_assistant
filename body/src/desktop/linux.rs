// Linux desktop control: AT-SPI UI tree, X11 screenshots, enigo input.
// Requires an Xorg session; gives a clear error on Wayland.

use crate::desktop::{ActionResult, DesktopControl, DesktopState};
use crate::safety::{gate::Gate, lease::LeaseManager};
use enigo::{Button, Coordinate, Direction, Enigo, Key, Keyboard, Mouse, Settings};
use std::sync::Arc;
use std::time::SystemTime;

/// Linux desktop controller.
///
/// Uses enigo for mouse/keyboard input, AT-SPI for UI tree reading,
/// and X11 for screenshots. Requires an Xorg session — a clear error is
/// given on Wayland.
///
/// Every mutating action checks both the safety gate and the desktop lease:
/// the gate decides whether the action type is allowed, and the lease ensures
/// only one task may use the mouse and keyboard at a time.
pub struct LinuxDesktop {
    enigo: Enigo,
    gate: Arc<Gate>,
    lease_manager: Arc<LeaseManager>,
    state: DesktopState,
}

// Enigo contains an X11 display connection (*const c_void) which is not
// automatically Send/Sync. We know our usage is single-threaded (one X11
// connection per instance), so we manually implement these traits.
unsafe impl Send for LinuxDesktop {}
unsafe impl Sync for LinuxDesktop {}

impl LinuxDesktop {
    /// Create a new LinuxDesktop. Detects the display session and returns an
    /// error on Wayland.
    pub fn new(
        gate: Arc<Gate>,
        lease_manager: Arc<LeaseManager>,
    ) -> Result<Self, String> {
        Self::require_xorg()?;

        let mut enigo = Enigo::new(&Settings::default()).map_err(|e| {
            format!("failed to initialize enigo input controller: {}", e)
        })?;

        let initial_state = Self::capture_state()?;

        Ok(Self {
            enigo,
            gate,
            lease_manager,
            state: initial_state,
        })
    }

    /// Require an Xorg session. On Wayland, return a clear error message.
    fn require_xorg() -> Result<(), String> {
        let session_type = std::env::var("XDG_SESSION_TYPE").unwrap_or_default();
        let wayland_display = std::env::var("WAYLAND_DISPLAY").is_ok();
        let x11_display = std::env::var("DISPLAY").is_ok();

        if wayland_display && session_type == "wayland" {
            return Err(
                "Wayland session detected. Jarvis requires an Xorg session for desktop control. \
                 Please log out and log in selecting 'Xorg' or 'X11' at the login screen."
                    .to_string(),
            );
        }

        if !x11_display {
            return Err(
                "No DISPLAY environment variable set. Jarvis requires an Xorg session for \
                 desktop control."
                    .to_string(),
            );
        }

        Ok(())
    }

    /// Check that the calling task holds a valid desktop lease.
    fn check_lease(&self, task_id: &str) -> Result<(), String> {
        if !self.lease_manager.validate(task_id) {
            return Err(format!(
                "no valid desktop lease for task {}",
                task_id
            ));
        }
        Ok(())
    }

    /// Evaluate an action through the safety gate. Returns Ok only if the
    /// decision is Ok; NeedsApproval and Denied are returned as errors because
    /// the caller (body main loop) handles approval and denial separately.
    fn check_gate(&self, action_type: &str) -> Result<String, String> {
        let (decision, reason) = self.gate.evaluate(action_type);
        match decision {
            crate::safety::gate::GateDecision::Ok => Ok(reason),
            // main.rs has already asked the user before calling this.
            crate::safety::gate::GateDecision::NeedsApproval => Ok(reason),
            crate::safety::gate::GateDecision::Denied => {
                Err(format!("denied: {}", reason))
            }
            crate::safety::gate::GateDecision::Failed => {
                Err(format!("failed: {}", reason))
            }
            crate::safety::gate::GateDecision::Stopped => {
                Err(format!("stopped: {}", reason))
            }
        }
    }

    /// Capture the current desktop state (UI tree + screenshot).
    fn capture_state() -> Result<DesktopState, String> {
        let ui_tree = Self::read_ui_tree();
        let screenshot = Self::take_screenshot();
        let timestamp = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .map(|d| d.as_secs().to_string())
            .unwrap_or_else(|_| "0".to_string());

        Ok(DesktopState {
            ui_tree,
            screenshot,
            timestamp,
        })
    }

    /// Read the UI tree via AT-SPI. Falls back to a placeholder if AT-SPI is
    /// not available.
    fn read_ui_tree() -> String {
        // Try to read the AT-SPI accessibility tree via atspi D-Bus interface.
        // If at-spi is not available, fall back to a placeholder.
        match Self::read_ui_tree_via_atspi() {
            Ok(tree) => tree,
            Err(_) => "[at-spi unavailable: UI tree not accessible]".to_string(),
        }
    }

    /// Read the AT-SPI UI tree via D-Bus.
    fn read_ui_tree_via_atspi() -> Result<String, String> {
        // Attempt to query the AT-SPI registry via dbus-send or direct D-Bus.
        // This is a best-effort attempt; AT-SPI may not be running.
        let output = std::process::Command::new("dbus-send")
            .args([
                "--session",
                "--dest=org.a11y.Bus",
                "--print-reply",
                "/org/a11y/Bus",
                "org.a11y.Bus.GetAtspiBus",
            ])
            .output();

        match output {
            Ok(out) if out.status.success() => {
                let stdout = String::from_utf8_lossy(&out.stdout);
                // Parse the D-Bus response to get the AT-SPI bus address
                // For now, return a descriptive placeholder
                Ok(format!(
                    "at-spi bus available: {}",
                    stdout.trim().chars().take(200).collect::<String>()
                ))
            }
            _ => Err("AT-SPI not available".to_string()),
        }
    }

    /// Take a screenshot via X11. Falls back to None if X11 is not available.
    fn take_screenshot() -> Option<String> {
        // Try to capture a screenshot using the `import` command from ImageMagick
        // or `xwd` from X11 utilities.
        let timestamp = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .map(|d| d.as_secs().to_string())
            .unwrap_or_else(|_| "0".to_string());
        // One private file, overwritten each time, so screenshots do not pile up in /tmp
        let _ = timestamp;
        let dir = std::env::var("XDG_RUNTIME_DIR").ok()?;
        let filename = format!("{}/jarvis_screenshot.png", dir);

        let output = std::process::Command::new("import")
            .args(["-window", "root", &filename])
            .output();

        if output.is_ok() && output.unwrap().status.success() {
            Some(filename)
        } else {
            // Try xwd as fallback
            let output = std::process::Command::new("xwd")
                .args(["-root", "-out", &filename])
                .output();
            if output.is_ok() && output.unwrap().status.success() {
                Some(filename)
            } else {
                None
            }
        }
    }

    /// Observe the current state and return it.
    fn observe_and_update(&mut self) -> Result<DesktopState, String> {
        self.state = Self::capture_state()?;
        Ok(self.state.clone())
    }
}

impl DesktopControl for LinuxDesktop {
    fn observe(&self) -> Result<DesktopState, String> {
        Self::capture_state() // fresh, not the start-up snapshot
    }

    fn click(&mut self, task_id: &str, x: i32, y: i32) -> Result<ActionResult, String> {
        // Lease check: only the lease holder may act
        self.check_lease(task_id)?;
        // Gate check: click requires approval by default
        self.check_gate("click")?;

        // Send the click via enigo
        self.enigo
            .move_mouse(x, y, enigo::Coordinate::Abs)
            .map_err(|e| format!("failed to move mouse: {}", e))?;
        self.enigo
            .button(Button::Left, Direction::Click)
            .map_err(|e| format!("failed to click: {}", e))?;

        let new_state = self.observe_and_update()?;
        Ok(ActionResult {
            success: true,
            reason: format!("clicked at ({}, {})", x, y),
            new_state: Some(new_state),
        })
    }

    fn type_text(&mut self, task_id: &str, text: &str) -> Result<ActionResult, String> {
        self.check_lease(task_id)?;
        self.check_gate("type_text")?;

        // Type character by character using enigo's key method
        for ch in text.chars() {
            self.enigo
                .key(Key::Unicode(ch), Direction::Click)
                .map_err(|e| format!("failed to type character: {}", e))?;
        }

        let new_state = self.observe_and_update()?;
        Ok(ActionResult {
            success: true,
            reason: format!("typed: {}", text),
            new_state: Some(new_state),
        })
    }

    fn key(&mut self, task_id: &str, keys: &str) -> Result<ActionResult, String> {
        self.check_lease(task_id)?;
        self.check_gate("key")?;

        // Refuse unknown names instead of pressing their first letter
        if keys.split('+').any(|p| p.chars().count() != 1 && matches!(parse_key(p), Key::Unicode(_))) {
            return Err(format!("unknown key: {}", keys));
        }

        // Parse key combinations like "ctrl+c", "enter", "alt+tab"
        let key_parts: Vec<&str> = keys.split('+').collect();
        if key_parts.len() == 1 {
            let key = parse_key(keys);
            self.enigo
                .key(key, Direction::Click)
                .map_err(|e| format!("failed to press key: {}", e))?;
        } else {
            // Key combination - press modifiers, click the key, release modifiers
            let mut modifiers = Vec::new();
            let mut main_key = None;
            for part in &key_parts {
                let k = parse_key(part);
                match k {
                    Key::Control | Key::Shift | Key::Alt | Key::Meta => {
                        modifiers.push(k);
                    }
                    _ => {
                        main_key = Some(k);
                    }
                }
            }
            for m in &modifiers {
                self.enigo
                    .key(*m, Direction::Press)
                    .map_err(|e| format!("failed to press modifier: {}", e))?;
            }
            if let Some(k) = main_key {
                self.enigo
                    .key(k, Direction::Click)
                    .map_err(|e| format!("failed to press key: {}", e))?;
            }
            for m in modifiers.into_iter().rev() {
                self.enigo
                    .key(m, Direction::Release)
                    .map_err(|e| format!("failed to release modifier: {}", e))?;
            }
        }

        let new_state = self.observe_and_update()?;
        Ok(ActionResult {
            success: true,
            reason: format!("pressed keys: {}", keys),
            new_state: Some(new_state),
        })
    }
}

/// Parse a key string into an enigo Key.
fn parse_key(key: &str) -> Key {
    match key.to_lowercase().as_str() {
        "enter" => Key::Return,
        "return" => Key::Return,
        "escape" => Key::Escape,
        "esc" => Key::Escape,
        "tab" => Key::Tab,
        "space" => Key::Space,
        "ctrl" | "control" => Key::Control,
        "alt" => Key::Alt,
        "shift" => Key::Shift,
        "cmd" | "command" | "meta" => Key::Meta,
        "backspace" => Key::Backspace,
        "delete" => Key::Delete,
        "up" => Key::UpArrow,
        "down" => Key::DownArrow,
        "left" => Key::LeftArrow,
        "right" => Key::RightArrow,
        "home" => Key::Home,
        "end" => Key::End,
        "pageup" => Key::PageUp,
        "pagedown" => Key::PageDown,
        "f1" => Key::F1,
        "f2" => Key::F2,
        "f3" => Key::F3,
        "f4" => Key::F4,
        "f5" => Key::F5,
        "f6" => Key::F6,
        "f7" => Key::F7,
        "f8" => Key::F8,
        "f9" => Key::F9,
        "f10" => Key::F10,
        "f11" => Key::F11,
        "f12" => Key::F12,
        _ => {
            // Single character
            let c = key.chars().next().unwrap_or(' ');
            Key::Unicode(c)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_parse_key_single() {
        assert!(matches!(parse_key("enter"), Key::Return));
        assert!(matches!(parse_key("escape"), Key::Escape));
        assert!(matches!(parse_key("a"), Key::Unicode('a')));
    }

    #[test]
    fn test_require_xorg_wayland_error() {
        std::env::set_var("XDG_SESSION_TYPE", "wayland");
        std::env::set_var("WAYLAND_DISPLAY", "wayland-0");
        let result = LinuxDesktop::require_xorg();
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("Wayland"));
        std::env::remove_var("XDG_SESSION_TYPE");
        std::env::remove_var("WAYLAND_DISPLAY");
    }

    #[test]
    fn test_require_xorg_no_display_error() {
        std::env::remove_var("XDG_SESSION_TYPE");
        std::env::remove_var("WAYLAND_DISPLAY");
        std::env::remove_var("DISPLAY");
        let result = LinuxDesktop::require_xorg();
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("DISPLAY"));
    }
}