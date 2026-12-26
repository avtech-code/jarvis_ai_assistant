// Windows stub that returns "not supported yet".

use crate::desktop::{ActionResult, DesktopControl, DesktopState};

/// Windows desktop control — not implemented yet.
pub struct WindowsDesktop;

impl WindowsDesktop {
    pub fn new() -> Result<Self, String> {
        Err("Windows support is not implemented yet".to_string())
    }
}

impl DesktopControl for WindowsDesktop {
    fn observe(&self) -> Result<DesktopState, String> {
        Err("Windows desktop control is not supported yet".to_string())
    }

    fn click(&mut self, _task_id: &str, _x: i32, _y: i32) -> Result<ActionResult, String> {
        Err("Windows desktop control is not supported yet".to_string())
    }

    fn type_text(
        &mut self,
        _task_id: &str,
        _text: &str,
    ) -> Result<ActionResult, String> {
        Err("Windows desktop control is not supported yet".to_string())
    }

    fn key(&mut self, _task_id: &str, _keys: &str) -> Result<ActionResult, String> {
        Err("Windows desktop control is not supported yet".to_string())
    }
}
