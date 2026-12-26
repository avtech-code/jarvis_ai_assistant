// Entry point for the Jarvis body (Rust).
mod audit;
mod audio;
mod bridge;
mod desktop;
mod safety;

use crate::audit::AuditLogger;
use crate::bridge::client::{BridgeClient, BridgeSender};
use crate::bridge::client::ClientConfig;
use crate::bridge::messages::BridgeMessage;
use crate::desktop::{FakeDesktop, DesktopControl, ActionResult, DesktopState};
use crate::safety::{gate::Gate, lease::LeaseManager, stop::StopController};
use serde_json::Value;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex as StdMutex};

#[tokio::main]
async fn main() {
    println!("jarvis body");

    let audit = Arc::new(AuditLogger::default());
    audit.log("body_start", "jarvis body starting");

    // Initialize safety gate from body/permissions.toml (path independent of CWD).
    // A missing or broken policy file is a startup error.
    let permissions_path = default_permissions_path();
    let gate = match Gate::load(&permissions_path) {
        Ok(g) => Arc::new(g),
        Err(e) => {
            eprintln!(
                "FATAL: could not load permissions policy from {:?}: {}",
                permissions_path, e
            );
            std::process::exit(1);
        }
    };

    // Initialize lease manager (one desktop lease at a time)
    let lease_manager = Arc::new(LeaseManager::new());

    // Initialize stop controller (emergency hotkey)
    let stop_controller = Arc::new(StopController::new());

    // Create the desktop controller
    let mut desktop: Box<dyn DesktopControl> = Box::new(FakeDesktop::new());

    #[cfg(target_os = "linux")]
    {
        if let Ok(ld) = crate::desktop::linux::LinuxDesktop::new(gate.clone(), lease_manager.clone()) {
            desktop = Box::new(ld);
        }
    }

    // Wrap desktop in Arc<tokio::sync::Mutex> so the async closure can mutate it
    let desktop = Arc::new(tokio::sync::Mutex::new(desktop));

    // Shared sender slot: populated by on_sender, read by on_message
    // Use std::sync::Mutex because on_sender is called synchronously
    let sender_slot: Arc<StdMutex<Option<BridgeSender>>> = Arc::new(StdMutex::new(None));
    let sender_slot_clone = sender_slot.clone();

    // Create the bridge client
    let token = std::env::var("JARVIS_BRIDGE_TOKEN").unwrap_or_default();
    let config = ClientConfig {
        host: "127.0.0.1".to_string(),
        port: 8765,
        token,
        ..Default::default()
    };
    let client = BridgeClient::new(config);

    let audit_clone = audit.clone();
    let gate_clone = gate.clone();
    let lease_clone = lease_manager.clone();
    let stop_clone = stop_controller.clone();
    let desktop_clone = desktop.clone();

    client.run(
        // on_message: handle incoming messages from the brain
        move |msg: BridgeMessage| {
            let audit = audit_clone.clone();
            let gate = gate_clone.clone();
            let lease = lease_clone.clone();
            let stop = stop_clone.clone();
            let desktop = desktop_clone.clone();
            let sender_slot = sender_slot_clone.clone();

            // Spawn an async task to handle the message (since on_message is not async)
            tokio::spawn(async move {
                match &msg {
                    BridgeMessage::Ping(_) => {
                        audit.log("received_ping", "keep-alive from brain");
                    }
                    BridgeMessage::Stop(stop_msg) => {
                        audit.log("received_stop", &stop_msg.reason);
                        stop.activate();
                        lease.revoke();
                    }
                    BridgeMessage::LeaseRequest(req) => {
                        let task_id = req.task_id.clone();

                        // Check if any lease is already active
                        if lease.has_active_lease() {
                            let _ = send_action_result(
                                &sender_slot,
                                &task_id,
                                "denied",
                                "lease already active",
                            ).await;
                            return;
                        }

                        // Issue a lease for this task
                        match lease.issue(task_id.clone(), 300) {
                            Ok(_) => {
                                audit.log(
                                    &format!("lease_granted task_id={}", task_id),
                                    "desktop lease granted",
                                );
                                let _ = send_action_result(
                                    &sender_slot,
                                    &task_id,
                                    "lease_granted",
                                    "desktop lease granted",
                                )
                                .await;
                            }
                            Err(e) => {
                                audit.log(
                                    &format!("lease_error task_id={}", task_id),
                                    &e.to_string(),
                                );
                                let _ = send_action_result(
                                    &sender_slot,
                                    &task_id,
                                    "denied",
                                    &format!("lease error: {}", e),
                                )
                                .await;
                            }
                        }
                    }
                    BridgeMessage::ActionRequest(req) => {
                        let task_id = req.task_id.clone();
                        let action_type = req.action_type.clone();
                        let payload = req.payload.clone();

                        audit.log(
                            &format!("action_request task_id={}", task_id),
                            &action_type,
                        );

                        // 1. Check the safety gate
                        let (gate_decision, gate_reason) = gate.evaluate(&action_type);
                        match gate_decision {
                            crate::safety::gate::GateDecision::Denied => {
                                audit.log(
                                    &format!("action_denied task_id={}", task_id),
                                    &gate_reason,
                                );
                                let _ = send_action_result(&sender_slot, &task_id, "denied", &gate_reason).await;
                                return;
                            }
                            crate::safety::gate::GateDecision::NeedsApproval => {
                                // Asked here in the body; the brain never supplies the answer.
                                let question = format!("{:?} {}", action_type, payload);
                                let answer = tokio::task::spawn_blocking(move || {
                                    crate::safety::approval::request_approval(&question)
                                })
                                .await;
                                if !matches!(answer, Ok(crate::safety::approval::ApprovalAnswer::Yes)) {
                                    audit.log("action_refused", &gate_reason);
                                    lease.revoke();
                                    let _ = send_action_result(&sender_slot, &task_id, "denied", "user refused").await;
                                    return;
                                }
                            }
                            crate::safety::gate::GateDecision::Failed => {
                                audit.log(
                                    &format!("action_failed task_id={}", task_id),
                                    &gate_reason,
                                );
                                let _ = send_action_result(&sender_slot, &task_id, "failed", &gate_reason).await;
                                return;
                            }
                            crate::safety::gate::GateDecision::Stopped => {
                                audit.log(
                                    &format!("action_stopped task_id={}", task_id),
                                    &gate_reason,
                                );
                                let _ = send_action_result(&sender_slot, &task_id, "stopped", &gate_reason).await;
                                return;
                            }
                            crate::safety::gate::GateDecision::Ok => {
                                // Proceed to lease check
                            }
                        }

                        // 2. Check the lease
                        if !lease.validate(&task_id) {
                            audit.log(
                                &format!("action_no_lease task_id={}", task_id),
                                "no valid desktop lease",
                            );
                            let _ = send_action_result(&sender_slot, &task_id, "denied", "no valid desktop lease").await;
                            return;
                        }

                        // 3. Execute via desktop
                        let mut desktop_lock = desktop.lock().await;
                        let result = execute_desktop_action(&mut *desktop_lock, &task_id, &action_type, &payload);

                        // 4. Observe after action
                        let _new_state = desktop_lock.observe().unwrap_or_else(|e| {
                            audit.log("observe_failed", &e);
                            crate::desktop::DesktopState {
                                ui_tree: "unknown".to_string(),
                                screenshot: None,
                                timestamp: "0".to_string(),
                            }
                        });

                        // 5. Revoke the lease - only one task may use desktop at a time
                        lease.revoke();

                        // 6. Reply with action_result
                        match result {
                            Ok(reason) => {
                                let _ = send_action_result(&sender_slot, &task_id, "ok", &reason).await;
                            }
                            Err(e) => {
                                let _ = send_action_result(&sender_slot, &task_id, "failed", &e).await;
                            }
                        }
                    }
                    _ => {}
                }
            });
        },
        // on_sender: store the sender for later use (called synchronously)
        move |sender: BridgeSender| {
            *sender_slot.lock().unwrap() = Some(sender);
        },
    )
    .await;
}

fn default_permissions_path() -> PathBuf {
    // Allow override via environment variable
    if let Ok(p) = std::env::var("JARVIS_PERMISSIONS_PATH") {
        return PathBuf::from(p);
    }
    // Resolve relative to the executable, not the current directory
    if let Ok(exe) = std::env::current_exe() {
        let mut candidates: Vec<PathBuf> = Vec::new();
        if let Some(parent) = exe.parent() {
            candidates.push(parent.join("permissions.toml"));
            candidates.push(parent.join("body/permissions.toml"));
            if let Some(grand) = parent.parent() {
                candidates.push(grand.join("body/permissions.toml"));
                if let Some(great_grand) = grand.parent() {
                    candidates.push(great_grand.join("body/permissions.toml"));
                    candidates.push(great_grand.join("permissions.toml"));
                }
            }
        }
        for candidate in candidates {
            if candidate.exists() {
                return candidate;
            }
        }
    }
    // Last resort: relative to CWD (only for development)
    PathBuf::from("body/permissions.toml")
}

/// Send an action_result reply to the brain.
async fn send_action_result(
    sender_slot: &Arc<StdMutex<Option<BridgeSender>>>,
    task_id: &str,
    status: &str,
    reason: &str,
) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    // Clone the sender while holding the lock, then release the lock before .await
    let sender = {
        let guard = sender_slot.lock().unwrap();
        guard.clone()
    };
    if let Some(sender) = sender {
        let status_enum = match status {
            "lease_granted" => crate::bridge::messages::ActionStatus::LeaseGranted,
            "ok" => crate::bridge::messages::ActionStatus::Ok,
            "denied" => crate::bridge::messages::ActionStatus::Denied,
            "needs_approval" => crate::bridge::messages::ActionStatus::NeedsApproval,
            "failed" => crate::bridge::messages::ActionStatus::Failed,
            "stopped" => crate::bridge::messages::ActionStatus::Stopped,
            _ => crate::bridge::messages::ActionStatus::Failed,
        };
        let result = crate::bridge::messages::BridgeMessage::ActionResult(
            crate::bridge::messages::ActionResult {
                task_id: task_id.to_string(),
                status: status_enum,
                reason: reason.to_string(),
            },
        );
        sender.send(result).await?;
    }
    Ok(())
}

/// Execute a desktop action and return the result reason.
fn execute_desktop_action(
    desktop: &mut Box<dyn DesktopControl>,
    task_id: &str,
    action_type: &str,
    payload: &Value,
) -> Result<String, String> {
    match action_type {
        "click" => {
            let x = payload.get("x").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
            let y = payload.get("y").and_then(|v| v.as_i64()).unwrap_or(0) as i32;
            desktop.click(task_id, x, y).map(|r| r.reason).map_err(|e| e.to_string())
        }
        "type_text" => {
            let text = payload.get("text").and_then(|v| v.as_str()).unwrap_or("");
            desktop.type_text(task_id, text).map(|r| r.reason).map_err(|e| e.to_string())
        }
        "key" => {
            let keys = payload.get("keys").and_then(|v| v.as_str()).unwrap_or("");
            desktop.key(task_id, keys).map(|r| r.reason).map_err(|e| e.to_string())
        }
        "observe" => {
            let _state = desktop.observe()?;
            Ok("observed".to_string())
        }
        _ => Err(format!("unsupported action type: {}", action_type)),
    }
}