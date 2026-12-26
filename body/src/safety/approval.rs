// Asks the user on screen and takes the answer locally.
// The answer never goes through the brain.

use std::io::{self, Write};

/// The result of an approval request.
#[derive(Debug, Clone, PartialEq)]
pub enum ApprovalAnswer {
    Yes,
    No,
}

/// Prompts the user on screen (stdout/stdin) for approval.
/// Returns Yes if the user answers 'y' or 'yes', No otherwise.
/// This runs on the body side; the answer never goes through the brain.
pub fn request_approval(action_description: &str) -> ApprovalAnswer {
    println!();
    println!("=== APPROVAL REQUIRED ===");
    println!("Action: {}", action_description);
    print!("Approve? (y/n): ");
    let _ = io::stdout().flush();

    let mut input = String::new();
    match io::stdin().read_line(&mut input) {
        Ok(_) => {
            let answer = input.trim().to_lowercase();
            if answer == "y" || answer == "yes" {
                ApprovalAnswer::Yes
            } else {
                ApprovalAnswer::No
            }
        }
        Err(_) => ApprovalAnswer::No,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_approval_answer_variants() {
        assert_eq!(ApprovalAnswer::Yes, ApprovalAnswer::Yes);
        assert_eq!(ApprovalAnswer::No, ApprovalAnswer::No);
        assert_ne!(ApprovalAnswer::Yes, ApprovalAnswer::No);
    }
}
