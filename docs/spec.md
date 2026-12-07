🤖 Intake agent: spec v5

**Status:** Complete, 0 blocking questions, 0 non-blocking
**Plan written by:** mixed (client brief, project manager spec, developer task list), for information only

## 1. Summary
A mobile-friendly web app that replaces the paper sign-up sheets on campus computer-lab doors. Students log in, see free time slots in Lab A, B and C, book a seat and cancel it. Campus Operations admin staff see who booked what and can close a lab for a day. After three wrong passwords in a row an account is locked, and the student can ask an admin for a one-time password reset link. It is for a pilot with about 20 students.

## 2. Users and roles
| Role | What they can do | Source |
|---|---|---|
| Student | Log in, see free slots, book, see own upcoming bookings, cancel own bookings. If locked out, request a password reset link from the login page and use the link an admin gives them to set a new password | [plan] [answer] |
| Admin (campus operations staff) | Log in, see all bookings for a lab on a day, close a lab for a date, see password reset requests and create reset links for students. Cannot book, see "My bookings" or cancel as a student (the API returns 403 to admins on those endpoints). An admin account has the same wrong-password limit but is unlocked by re-running the account import on the server, not by a link | [plan] [assumed] [answer] |

## 3. User stories
| ID | As a… I can… so that… | Priority | Source |
|---|---|---|---|
| US-1 | As a student, I can log in so the system knows who I am | Must | [plan] |
| US-2 | As a student, I can see the free slots for each lab for the next 7 days so I can pick a time | Must | [plan] [assumed] (7 dates: today plus 6, Q9) |
| US-3 | As a student, I can book a free 1-hour slot so a seat is mine when I arrive | Must | [plan] [assumed] (slot length: Q1) |
| US-4 | As a student, I can see my upcoming bookings | Must | [plan] |
| US-5 | As a student, I can cancel a booking that hasn't started yet so someone else can have the seat | Must | [plan] |
| US-6 | As an admin, I can see all bookings for a lab on a given day so I know who booked what | Must | [plan] |
| US-7 | As an admin, I can close a lab for a date, which cancels the bookings on it (exams, maintenance) | Should | [plan] |
| US-9 | As the system owner, I want an account locked after 3 wrong passwords in a row so that passwords can't be guessed freely | Must | [answer] (story); [assumed] (priority, Q21) |
| US-10 | As a locked-out student, I can request a password reset link from the login page so that I can get back in | Must | [answer] (story); [assumed] (priority, Q21) |
| US-11 | As an admin, I can see reset requests and create a one-time reset link for a student, which I send to them myself outside the app | Must | [answer] (story); [assumed] (priority, Q21) |
| US-12 | As a student with a reset link, I can set a new password so that my account is unlocked | Must | [answer] (story); [assumed] (what the page does, Q19; priority, Q21) |

US-8 (email to a student when an admin cancels a booking, Could) is Out of scope, see section 9.

## 4. Acceptance criteria
**US-1 Log in**
- A student can log in with student number and password and is identified on every later request. [plan] [assumed]
- The login works on a phone-sized screen. [plan]
- A student who logs in cannot reach admin screens or actions; an admin is recognised by the `is_admin` flag. [plan] [assumed]
- An admin who logs in cannot use the booking, My bookings or cancel endpoints; the API returns 403. [assumed]
- A correct login before the account is locked resets the wrong-password count to 0. [answer]

**US-2 See free slots**
- A student picks a lab and a date and sees each slot with its free-seat count. [plan]
- Only 7 dates can be viewed: today plus the next 6 days, as calendar dates in Africa/Johannesburg. Any other date is refused. [assumed]
- Only slots within opening hours (08:00-18:00, Monday to Friday) are shown, 10 one-hour slots per lab per day. [plan] [assumed]
- A closed lab shows no free slots for the closed date. [plan]
- Labs with `is_active = false` are not listed. [assumed]

**US-3 Book a slot**
- A student can't book a slot that is already full; the API answers 409. [plan]
- A student can't hold more than 2 bookings on the same day. [plan] [assumed]
- The 2-per-day count includes every not-cancelled booking whose slot falls on that Africa/Johannesburg calendar date, across all labs, including bookings already over. Bookings cancelled by the student or by an admin don't count. [assumed]
- A student can't book a slot in the past. [plan]
- A student can book a slot only while its start time is still in the future. [assumed]
- A student can book only inside the same 7-date window as US-2 (today plus 6 days); the API refuses anything else. [assumed]
- A student can't book a lab with `is_active = false`. [assumed]
- A student can't hold two bookings for the same time slot, in the same lab or across labs. [assumed]
- After booking, the slot shows one fewer free seat. [plan]

**US-4 My bookings**
- A student sees their own upcoming bookings with lab, date and time. [plan]
- A booking cancelled by an admin stays in the list, shown as "Cancelled by admin". [assumed]
- A booking the student cancelled themselves is not shown. [plan]

**US-5 Cancel**
- A student can cancel a booking that hasn't started yet. [plan]
- Cancelling frees the seat immediately. [plan]
- A student can only cancel their own bookings. [plan]

**US-6 Admin bookings view**
- An admin picks a lab and a date and sees all bookings on it, with who booked each. [plan]
- Students can't reach the admin view or admin actions. [plan]

**US-7 Close a lab (Should)**
- A closed lab shows no free slots for that date. [plan]
- Existing bookings on that date are cancelled and marked as cancelled by admin. [plan] [assumed]
- An admin can close a lab for today or any future date, with no upper limit. A past date is refused. [assumed]
- Closing today cancels every not-cancelled booking on that date, including any that have already started. [assumed]
- Closing a lab-date that is already closed returns 409. [assumed]
- No notification is sent to the students affected. [assumed]

**US-9 Lock after 3 wrong passwords**
- Three wrong passwords in a row lock the account. [answer]
- The same limit applies to admin accounts. [answer]
- There is no automatic unlock: a locked account stays locked until a reset link is used (student) or the account import is re-run on the server (admin). [answer]
- A locked account cannot log in, even with the correct password. The refusal says the account is locked, so the login page can show the "Request a reset link" button. [assumed]
- A student number that doesn't exist gets the same 401 as a wrong password and never creates a lock. Wrong passwords are counted only while the account isn't locked. [assumed]

**US-10 Request a reset link**
- Once an account is locked, the login page shows a "Request a reset link" button. [answer]
- Pressing it creates a request that appears on the admin screen. [answer]
- Only a locked student account can make a request. The request needs only the student number, since the student can't log in. [assumed]
- One open request per student: repeating the request while one is open returns the existing one. [assumed]
- For a locked admin account the login page shows no request button, only the message "This account is locked. Ask whoever runs the server to unlock it." No request is created. [assumed]

**US-11 Admin creates a reset link**
- The admin screen lists reset requests. [answer]
- The admin creates the link and sends it to the student themselves, outside the app; the app sends no email or SMS. [answer]
- The link works once and expires after 24 hours. [answer]
- The admin presses "Create link" next to an open request; an admin can create a link only from an open request. [assumed]
- Creating a new link for the same student makes the earlier unused link stop working. [assumed]
- The app shows the full link once, with a copy button. The link opens a page on the same site, with a long random token in the path. [assumed]
- Once a link is created, the request is marked done and drops off the default list. [assumed]

**US-12 Use a reset link**
- A student who opens a valid link can set a new password by typing it twice. [assumed]
- The new password must be at least 8 characters. [assumed]
- Setting the new password unlocks the account, sets the wrong-password count to 0, and the link can't be used again. The student is sent to the login page and is not logged in automatically. [assumed]
- A link that has been used, has expired or is unknown shows "This link is no longer valid. Ask an admin for a new one" and changes nothing. [assumed]

## 5. Business rules
- Labs are open 08:00-18:00, Monday to Friday. [plan]
- Slots are 1 hour long, so 10 slots per lab per day. [plan] [assumed]
- Three labs: Lab A, Lab B, Lab C, each with 30 seats. [plan]
- Seats are counted, not assigned: a booking takes one seat in a slot, not a named computer. [plan]
- A student can hold at most 2 bookings on the same day (so at most 2 hours a day). [plan] [assumed]
- What counts toward the 2: every not-cancelled booking whose slot is on that Africa/Johannesburg calendar date, across all labs, including bookings already over; cancelled bookings (by student or admin) don't count. [assumed]
- A student can hold at most one booking per time slot across all labs. [assumed]
- Booking window: 7 dates, today plus the next 6 days, as calendar dates in Africa/Johannesburg. Slots are viewable and bookable only inside it. [plan] [assumed]
- A booking can't be made in the past, and a slot can be booked only while its start time is in the future. [plan] [assumed]
- A booking can only be cancelled before it starts. [plan]
- Double booking (full slot) returns 409. [plan]
- Closing a lab for a date cancels the existing bookings on that date. [plan]
- A lab can be closed for today or any future date, no upper limit; past dates are refused; closing an already-closed lab-date returns 409. [assumed]
- Closing today also cancels bookings that have already started. [assumed]
- Admin-cancelled bookings stay visible to the student as "Cancelled by admin"; no email, SMS or other notification is sent. [assumed]
- Admins cannot book or cancel seats; those endpoints return 403 to admins. [assumed]
- Accounts are created by seed script only. An admin runs the script, which reads a CSV (student_number, password, is_admin) from `backend/seed_data/accounts.csv`. A sample `accounts.sample.csv` is committed; the real file is not. There is no import screen or endpoint and no self-registration. [assumed]
- Re-running the seed script (the account import): it creates accounts that are missing. For an account that already exists it never changes the password. For existing admin accounts (is_admin = true) it also clears the lock and sets the wrong-password count to 0. It never touches the lock state of student accounts (students use reset links). To change an admin's forgotten password, remove that account from the database and run the import again. [assumed] A locked admin account is unlocked by re-running this import on the server. [answer]
- `Lab.is_active = false` labs are not listed and can't be booked. There is no screen to change it (seed or database only). All three seeded labs are active. [assumed]
- Pilot size: 20 students. [plan]
- Times are stored in UTC and displayed in Africa/Johannesburg. [plan] [default]
- Wrong-password limit: 3 wrong passwords in a row lock the account. A correct login before that resets the count to 0. [answer]
- A locked account stays locked until it is unlocked; there is no automatic unlock and no time limit on the lock. [answer]
- Once an account is locked, the login page shows a "Request a reset link" button; the request appears on the admin screen. [answer]
- The admin creates the reset link and sends it to the student themselves, outside the app, because there is no email or SMS service. [answer]
- A reset link works once and expires after 24 hours. [answer]
- Admin accounts have the same limit but are unlocked by re-running the account import on the server, not by a link. [answer]
- Known and accepted risk: anyone who knows a student number can lock that student out with three wrong passwords. [answer]
- Login with a locked account is refused even with the correct password, with a response that says the account is locked. A student number that doesn't exist gets the same 401 as a wrong password and never locks anything. Wrong passwords are counted only while the account isn't locked. [assumed]
- Reset request: only a locked student account can make one, needing only the student number. One open request per student; repeating it while one is open returns the existing one. It stores the student, the time requested and a status: open, or done once the admin has created a link for it. Done requests drop off the default list. [assumed]
- Locked admin accounts get only the message "This account is locked. Ask whoever runs the server to unlock it." and no request is created. [assumed]
- Reset link creation: from an open request only. The app shows the full link once, with a copy button. Creating a link for a student invalidates any earlier unused link for them. The link opens a page on the same site, with a long random token. [assumed]
- Setting a new password through a link: typed twice, at least 8 characters. On success the password changes, the account is unlocked, the wrong-password count is 0, the link can't be used again, and the student goes to the login page (not logged in automatically). A used, expired or unknown link shows "This link is no longer valid. Ask an admin for a new one" and changes nothing. [assumed]
- Existing logins are not ended by a lock or a password reset. A login that already exists stays valid until it expires on its own; the lock and reset affect only new logins. [assumed]

## 6. Data
| Entity | Key fields | Source |
|---|---|---|
| Lab | id, name, seats, is_active; seeded with Lab A, Lab B, Lab C at 30 seats, all active. `is_active = false` hides the lab and blocks booking | [plan] [assumed] |
| Slot | id, lab_id, start_time, end_time (1 hour) | [plan] [assumed] |
| Booking | id, slot_id, user_id, created_at, cancelled_at | [plan] |
| Booking.cancelled_by | records whether a cancellation was by the student or by an admin, so "Cancelled by admin" can be shown | [assumed] |
| User | id, student_number, password_hash, is_admin | [plan] [assumed] |
| User lock state | the count of wrong passwords in a row, and whether the account is locked. Exact fields are left to the architect | [answer] |
| Reset request | one per request from a locked student, shown on the admin screen. Fields: student, requested time, status (open or done). One open request per student | [answer] (it exists); [assumed] (fields, status, Q17) |
| Reset link | created by an admin for a student from an open request, single use, expires 24 hours after creation. Other fields: long random token, who created it, when it was used. A newer link for the same student invalidates earlier unused ones | [answer] (single use, 24 hours); [assumed] (the rest, Q18) |
| Closure | lab_id, date (created by `POST /admin/labs/{id}/closures`; the plan lists no table for it). One closure per lab and date | [plan] [assumed] |
| Seed accounts file | `backend/seed_data/accounts.csv` with columns student_number, password, is_admin; sample committed as `accounts.sample.csv` | [assumed] |

## 7. Screens
| Screen | Who uses it | What's on it | Source |
|---|---|---|---|
| Login | Student, admin | Student number and password sign-in. When the account is locked, a "Request a reset link" button for locked student accounts only; locked admin accounts see only the locked message | [plan] [answer] [assumed] |
| Lab and slot picker | Student | Lab and date picker (7 dates), slot grid with free seats, book action | [plan] [assumed] |
| My bookings | Student | Upcoming bookings with a cancel button; admin-cancelled bookings shown as "Cancelled by admin" | [plan] [assumed] |
| Admin bookings | Admin | Table of bookings by lab and date, close-lab button | [plan] |
| Reset requests | Admin | List of password reset requests, and a way to create a one-time reset link for a student. Whether it is part of the Admin bookings screen or its own page is left to the architect; the admin presses "Create link" next to an open request and sees the full link once, with a copy button | [answer] [assumed] |
| Set new password | Student with a reset link | New password typed twice (at least 8 characters), opened from the link; a used, expired or unknown link shows "This link is no longer valid. Ask an admin for a new one" | [assumed] |

## 8. Platform and stack
- Responsive web app that works on phones; no native app. [plan]
- Backend: FastAPI. [plan] Python 3.12. [default]
- Database: SQLite via SQLAlchemy, Alembic migrations. [plan]
- Frontend: React with Vite. [plan] TypeScript. [default]
- Tests: pytest for the backend. [plan] Playwright for end-to-end. [default]
- Packaging: Docker and docker compose. [plan]
- CI: tests run on every PR. [plan] On GitHub Actions. [default]
- Login method: student number and password; a JWT is returned by `POST /auth/login`; JWT secret in `.env`. [plan] [assumed]
- Password recovery: admin-issued one-time reset link, delivered by the admin outside the app (no email or SMS service). [answer]
- Deployment: out of scope for the prototype. [default]

## 9. Out of scope
- Payments. [plan]
- Booking a specific computer (seats are counted, not assigned). [plan]
- Mobile app (web only). [plan]
- Email or SMS of any kind, including US-8 (email to a student when an admin cancels a booking) and sending reset links. [assumed] [answer]
- Reopening a closed lab, and an admin cancelling a single booking. [assumed]
- An account import screen or endpoint, and self-registration. [assumed]
- A screen to change `Lab.is_active`. [assumed]
- Automatic unlock of a locked account. [answer]
- Reset links for admin accounts (they are unlocked by re-running the account import). [answer]

## 10. Open questions
None.

## 11. Changes since last version
The `🤖 Orchestrator (autopilot)` comment after spec v4 accepted the suggested answers to questions 15-22, so each change below is tagged `[assumed]` and a human should review it after the run. No question was answered by a human in this version, and nothing from v4 was removed.
- Q15: re-running the seed script never changes the password of an existing account. It creates missing accounts, and for existing admin accounts also clears the lock and sets the count to 0. It never touches student lock state. A forgotten admin password is changed by removing the account and re-running the import. Updates section 5 (seed script rules). This settles the risk the human raised about rule 5.17.
- Q16: a locked account is refused even with the correct password, with a "locked" response; an unknown student number gets the same 401 as a wrong password and never locks anything; wrong passwords are counted only while unlocked. Updates US-9 and section 5.
- Q17: only a locked student account can request; one open request per student; a request stores student, time and status (open or done). Updates US-10, section 5 and section 6.
- Q18: the admin presses "Create link" on an open request and sees the full link once with a copy button; a new link invalidates earlier unused ones; the link opens a page on the same site with a long random token. Updates US-11, section 5, section 6 and section 7.
- Q19: new password typed twice, at least 8 characters; success unlocks the account, resets the count, uses up the link and sends the student to the login page; an invalid link shows "This link is no longer valid. Ask an admin for a new one". Updates US-12, section 5 and section 7.
- Q20: a locked admin sees only "This account is locked. Ask whoever runs the server to unlock it." and no request is created. Updates US-10, section 5 and section 7.
- Q21: US-9 to US-12 are Must.
- Q22: existing logins are not ended by a lock or a reset. Added to section 5.
- Status moves from Needs info to Complete. No pending tags remain.
