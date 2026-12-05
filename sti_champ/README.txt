STI CHAMP — OFFLINE DEVELOPMENT BUILD
====================================

WHAT CHANGED IN THIS VERSION
----------------------------
- Blue and gold visual theme.
- Uploaded STI CHAMP competition image is used as the full login background.
- No public student registration page.
- Student accounts are provisioned by the school from an authorized CSV.
- Students sign in with their School ID and the initial password supplied by school.
- Students can change their password inside My Account.
- Branch is assigned from the imported school record; students cannot select it.
- School Branches directory lets signed-in users browse student names and teams in other branches. School ID numbers and passwords are never shown in the directory.
- Overview now includes a branch-specific leaderboard. It remains empty until verified results are entered.
- Clubs are hidden/cleared from the current interface. No sample clubs are generated.
- Events, streams, scrimmages, and leaderboard entries remain empty until real data exists.

TECH STACK
----------
- Python standard-library HTTP server: API, authentication, roles, database
- SQLite: student accounts, events, scrimmages, sessions, leaderboard
- HTML + JavaScript + locally stored CSS/Tailwind output
- Rust helper: validates the student account CSV before Python imports it
- Local images; no CDN, external fonts, or remote image requests

RUN LOCALLY (NO INTERNET REQUIRED)
----------------------------------
1. Extract the ZIP.
2. Open a terminal in the sti_champ_offline folder.
3. Run: python app.py
   Windows alternative: py app.py
4. Open http://127.0.0.1:8000
5. Stop with Ctrl+C.

CREATE STUDENT ACCOUNTS FROM THE SCHOOL ROSTER
----------------------------------------------
The school/authorized branch administrator prepares a private CSV using:
  data/student_roster_template.csv

Required columns:
  school_id,full_name,branch,initial_password

Example row:
  202600123,Juan Dela Cruz,STI Davao,SchoolIssuedPass123

Branches currently configured:
  STI Davao, STI Tagum, STI General Santos, STI Koronadal

Import from the project folder:
  python tools/manage.py import-roster roster.csv

The import creates a student login using the School ID and initial password.
The branch comes from the imported record, not from a student form. Re-importing
an existing student updates their name/branch but does not overwrite their
chosen password. Give credentials to students privately. Delete the plaintext
CSV after import and store it securely outside the website folder.

Optional Rust validation:
  rustc rust/roster_check.rs -o roster_check.exe
  .\roster_check.exe roster.csv

STAFF ACCOUNTS
--------------
There is no public staff registration. Create staff accounts privately:
  python tools/manage.py create-staff --school-id ADM-DAVAO --name "Branch Admin" --role admin --branch "STI Davao"
  python tools/manage.py create-staff --school-id OPS-DAVAO --name "Stream Operator" --role operator --branch "STI Davao"
  python tools/manage.py create-staff --school-id REP-DAVAO --name "Team Rep" --role representative --branch "STI Davao" --team "Team Name"

ROLES
-----
Student: sign in, browse branch directory, see events/leaderboard/streams.
Group representative: submit scrimmage requests for their team.
Branch administrator: publish branch events and approve branch scrimmages.
Operator: control the branch's prototype website broadcast.

BRANCH DIRECTORY PRIVACY
------------------------
Directory displays student names and team labels only. It does not expose
School ID numbers, passwords, enrollment codes, or other private account data.
Obtain school approval and apply the school's student-data privacy policy before
using real student information. Consider consent and visibility rules before
publishing student names to other branches.

LEADERBOARD
-----------
The dashboard and leaderboard page show verified branch rankings only. The
leaderboard starts empty. The current prototype has not yet implemented the
complete match-result verification and scoring workflow, so no rankings should
be manually treated as official until that feature is built.

PUBLIC INTERNET ACCESS
----------------------
For access from different Wi-Fi networks, deploy to an always-on VPS or school
server with a public domain and HTTPS reverse proxy. The local Python server is
for development and should not be exposed directly to the public internet.
See DEPLOY_PUBLIC.txt. Real deployment requires security review and STI approval.

SECURITY AND LIMITATIONS
------------------------
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes.
- Student accounts can only be created through the private roster import.
- Staff roles are provisioned privately by the server administrator.
- Password changes require the current password.
- Complete audit history, password recovery, match verification/scoring, and
  production-grade video streaming are not implemented yet.
- The current camera relay is a prototype and not a production livestream system.
- Obtain STI authorization and data-protection review before using real records.
This is a development prototype, not an STI-approved production service.
