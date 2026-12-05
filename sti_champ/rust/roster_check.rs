// Small Rust helper: checks the school roster CSV before Python imports it.
// Expected columns: school_id,full_name,branch,initial_password
// Keep initial passwords private; do not upload this CSV to public repositories.
use std::{env, fs};
fn main() {
    let path = env::args().nth(1).unwrap_or_else(|| {
        eprintln!("Usage: roster_check <student_roster.csv>"); std::process::exit(2)
    });
    let content = fs::read_to_string(&path).unwrap_or_else(|e| {
        eprintln!("Cannot read {path}: {e}"); std::process::exit(2)
    });
    let mut lines = content.lines();
    let header = lines.next().unwrap_or("").trim().trim_start_matches('\u{feff}');
    let required = ["school_id", "full_name", "branch", "initial_password"];
    let columns: Vec<&str> = header.split(',').map(str::trim).collect();
    if required.iter().any(|c| !columns.contains(c)) {
        eprintln!("CSV header must contain: school_id,full_name,branch,initial_password");
        std::process::exit(1);
    }
    let mut valid = 0usize;
    for (idx, line) in lines.enumerate() {
        if line.trim().is_empty() { continue; }
        let fields: Vec<&str> = line.split(',').collect();
        if fields.len() != columns.len() {
            eprintln!("Line {}: wrong number of comma-separated fields", idx + 2); std::process::exit(1);
        }
        let get = |name: &str| -> &str { fields[columns.iter().position(|c| *c == name).unwrap()] .trim() };
        if get("school_id").is_empty() || get("full_name").is_empty() || get("branch").is_empty() || get("initial_password").len() < 10 {
            eprintln!("Line {}: missing value or initial password shorter than 10 characters", idx + 2); std::process::exit(1);
        }
        valid += 1;
    }
    println!("Roster check passed: {valid} student row(s). Python can now import this CSV.");
}
