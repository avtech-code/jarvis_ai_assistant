// Common trait for every platform: observe, click, type_text, key.

#[cfg(target_os = "linux")]
pub mod linux;
#[cfg(target_os = "windows")]
pub mod windows;
pub mod screen;

use serde::{Deserialize, Serialize};

/// The current state of the UI, returned after observe.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DesktopState {
    /// A serialized representation of the UI tree (e.g. from AT-SPI).
    pub ui_tree: String,
    /// Optional screenshot (base64-encoded or file path).
    pub screenshot: Option<String>,
    /// Timestamp of the observation.
    pub timestamp: String,
}

/// Result of a desktop action, including the new observed state.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActionResult {
    pub success: bool,
    pub reason: String,
    pub new_state: Option<DesktopState>,
}

/// Common trait for desktop control on every platform.
///
/// Every action method takes a `task_id` so the desktop lease can be enforced:
/// only the task holding a valid lease may perform desktop actions.
pub trait DesktopControl: Send + Sync {
    /// Observe the current UI state (no lease required — read-only).
    fn observe(&self) -> Result<DesktopState, String>;

    /// Click at screen coordinates (x, y). Requires a valid lease for task_id.
    fn click(&mut self, task_id: &str, x: i32, y: i32) -> Result<ActionResult, String>;

    /// Type text into the currently focused field. Requires a valid lease for task_id.
    fn type_text(&mut self, task_id: &str, text: &str) -> Result<ActionResult, String>;

    /// Press a key or key combination (e.g. "ctrl+c", "enter"). Requires a valid lease for task_id.
    fn key(&mut self, task_id: &str, keys: &str) -> Result<ActionResult, String>;
}

/// A fake desktop for testing, implementing DesktopControl in-memory.
#[derive(Debug, Clone)]
pub struct FakeDesktop {
    pub state: DesktopState,
    pub clicks: Vec<(i32, i32)>,
    pub typed_text: Vec<String>,
    pub pressed_keys: Vec<String>,
}

impl FakeDesktop {
    pub fn new() -> Self {
        Self {
            state: DesktopState {
                ui_tree: "initial".to_string(),
                screenshot: None,
                timestamp: "0".to_string(),
            },
            clicks: Vec::new(),
            typed_text: Vec::new(),
            pressed_keys: Vec::new(),
        }
    }

    pub fn with_state(mut self, state: DesktopState) -> Self {
        self.state = state;
        self
    }
}

impl Default for FakeDesktop {
    fn default() -> Self {
        Self::new()
    }
}

impl DesktopControl for FakeDesktop {
    fn observe(&self) -> Result<DesktopState, String> {
        Ok(self.state.clone())
    }

    fn click(&mut self, _task_id: &str, x: i32, y: i32) -> Result<ActionResult, String> {
        self.clicks.push((x, y));
        Ok(ActionResult {
            success: true,
            reason: format!("clicked at ({}, {})", x, y),
            new_state: Some(self.observe()?),
        })
    }

    fn type_text(&mut self, _task_id: &str, text: &str) -> Result<ActionResult, String> {
        self.typed_text.push(text.to_string());
        Ok(ActionResult {
            success: true,
            reason: format!("typed: {}", text),
            new_state: Some(self.observe()?),
        })
    }

    fn key(&mut self, _task_id: &str, keys: &str) -> Result<ActionResult, String> {
        self.pressed_keys.push(keys.to_string());
        Ok(ActionResult {
            success: true,
            reason: format!("pressed keys: {}", keys),
            new_state: Some(self.observe()?),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_fake_desktop_observe() {
        let desktop = FakeDesktop::new();
        let state = desktop.observe().unwrap();
        assert_eq!(state.ui_tree, "initial");
        assert!(state.screenshot.is_none());
    }

    #[test]
    fn test_fake_desktop_click() {
        let mut desktop = FakeDesktop::new();
        let result = desktop.click("task-1", 100, 200).unwrap();
        assert!(result.success);
        assert_eq!(result.reason, "clicked at (100, 200)");
        assert_eq!(desktop.clicks, vec![(100, 200)]);
        assert!(result.new_state.is_some());
    }

    #[test]
    fn test_fake_desktop_type_text() {
        let mut desktop = FakeDesktop::new();
        let result = desktop.type_text("task-1", "hello world").unwrap();
        assert!(result.success);
        assert_eq!(result.reason, "typed: hello world");
        assert_eq!(desktop.typed_text, vec!["hello world"]);
    }

    #[test]
    fn test_fake_desktop_key() {
        let mut desktop = FakeDesktop::new();
        let result = desktop.key("task-1", "ctrl+c").unwrap();
        assert!(result.success);
        assert_eq!(result.reason, "pressed keys: ctrl+c");
        assert_eq!(desktop.pressed_keys, vec!["ctrl+c"]);
    }

    #[test]
    fn test_fake_desktop_returns_new_state_after_every_action() {
        let mut desktop = FakeDesktop::new();
        let _ = desktop.click("task-1", 10, 20);
        let _ = desktop.type_text("task-1", "abc");
        let _ = desktop.key("task-1", "enter");

        let click_result = desktop.click("task-1", 1, 1).unwrap();
        assert!(click_result.new_state.is_some());
        let state = click_result.new_state.unwrap();
        assert_eq!(state.ui_tree, "initial");
    }

    #[test]
    fn test_desktop_state_serialization() {
        let state = DesktopState {
            ui_tree: "test tree".to_string(),
            screenshot: Some("screenshot.png".to_string()),
            timestamp: "123".to_string(),
        };
        let json = serde_json::to_string(&state).unwrap();
        let parsed: DesktopState = serde_json::from_str(&json).unwrap();
        assert_eq!(parsed.ui_tree, "test tree");
        assert_eq!(parsed.screenshot, Some("screenshot.png".to_string()));
        assert_eq!(parsed.timestamp, "123");
    }

    #[test]
    fn test_action_result_serialization() {
        let result = ActionResult {
            success: true,
            reason: "ok".to_string(),
            new_state: None,
        };
        let json = serde_json::to_string(&result).unwrap();
        let parsed: ActionResult = serde_json::from_str(&json).unwrap();
        assert!(parsed.success);
        assert_eq!(parsed.reason, "ok");
        assert!(parsed.new_state.is_none());
    }
}
