🤖 Intake agent: spec v3

**Status:** Complete, 0 blocking questions, 0 non-blocking
**Plan written by:** mixed (client brief, project manager spec, developer task list), for information only

## 1. Summary
A mobile-friendly web app that replaces the paper sign-up sheets on campus computer-lab doors. Students log in, see free time slots in Lab A, B and C, book a seat and cancel it. Campus Operations admin staff see who booked what and can close a lab for a day. It is for a pilot with about 20 students.

## 2. Users and roles
| Role | What they can do | Source |
|---|---|---|
| Student | Log in, see free slots, book, see own upcoming bookings, cancel own bookings | [plan] |
| Admin (campus operations staff) | Log in, see all bookings for a lab on a day, close a lab for a date. Cannot book, see "My bookings" or cancel as a student (the API returns 403 to admins on those endpoints) | [plan] [assumed] |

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

US-8 (email to a student when an admin cancels a booking, Could) is Out of scope, see section 9.

## 4. Acceptance criteria
**US-1 Log in**
- A student can log in with student number and password and is identified on every later request. [plan] [assumed]
- The login works on a phone-sized screen. [plan]
- A student who logs in cannot reach admin screens or actions; an admin is recognised by the `is_admin` flag. [plan] [assumed]
- An admin who logs in cannot use the booking, My bookings or cancel endpoints; the API returns 403. [assumed]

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
- `Lab.is_active = false` labs are not listed and can't be booked. There is no screen to change it (seed or database only). All three seeded labs are active. [assumed]
- Pilot size: 20 students. [plan]
- Times are stored in UTC and displayed in Africa/Johannesburg. [plan] [default]

## 6. Data
| Entity | Key fields | Source |
|---|---|---|
| Lab | id, name, seats, is_active; seeded with Lab A, Lab B, Lab C at 30 seats, all active. `is_active = false` hides the lab and blocks booking | [plan] [assumed] |
| Slot | id, lab_id, start_time, end_time (1 hour) | [plan] [assumed] |
| Booking | id, slot_id, user_id, created_at, cancelled_at | [plan] |
| Booking.cancelled_by | records whether a cancellation was by the student or by an admin, so "Cancelled by admin" can be shown | [assumed] |
| User | id, student_number, password_hash, is_admin | [plan] [assumed] |
| Closure | lab_id, date (created by `POST /admin/labs/{id}/closures`; the plan lists no table for it). One closure per lab and date | [plan] [assumed] |
| Seed accounts file | `backend/seed_data/accounts.csv` with columns student_number, password, is_admin; sample committed as `accounts.sample.csv` | [assumed] |

## 7. Screens
| Screen | Who uses it | What's on it | Source |
|---|---|---|---|
| Login | Student, admin | Student number and password sign-in | [plan] [assumed] |
| Lab and slot picker | Student | Lab and date picker (7 dates), slot grid with free seats, book action | [plan] [assumed] |
| My bookings | Student | Upcoming bookings with a cancel button; admin-cancelled bookings shown as "Cancelled by admin" | [plan] [assumed] |
| Admin bookings | Admin | Table of bookings by lab and date, close-lab button | [plan] |

## 8. Platform and stack
- Responsive web app that works on phones; no native app. [plan]
- Backend: FastAPI. [plan] Python 3.12. [default]
- Database: SQLite via SQLAlchemy, Alembic migrations. [plan]
- Frontend: React with Vite. [plan] TypeScript. [default]
- Tests: pytest for the backend. [plan] Playwright for end-to-end. [default]
- Packaging: Docker and docker compose. [plan]
- CI: tests run on every PR. [plan] On GitHub Actions. [default]
- Login method: student number and password; a JWT is returned by `POST /auth/login`; JWT secret in `.env`. [plan] [assumed]
- Deployment: out of scope for the prototype. [default]

## 9. Out of scope
- Payments. [plan]
- Booking a specific computer (seats are counted, not assigned). [plan]
- Mobile app (web only). [plan]
- Email or SMS of any kind, including US-8 (email to a student when an admin cancels a booking). [assumed]
- Reopening a closed lab, and an admin cancelling a single booking. [assumed]
- An account import screen or endpoint, and self-registration. [assumed]
- A screen to change `Lab.is_active`. [assumed]

## 10. Open questions
None.

## 11. Changes since last version
The `🤖 Orchestrator (autopilot)` comment after spec v2 accepted the suggested answers to the architect's questions 9-14, so each change below is tagged `[assumed]` and a human should review it after the run.
- Q9: the booking window is 7 dates (today plus 6), in Africa/Johannesburg. Both viewing and booking are limited to it. This replaces the loose "today up to 7 days ahead" wording in US-2 and adds a booking-window criterion to US-3.
- Q10: admins can close a lab for today or any future date with no upper limit. Past dates are refused. Closing today cancels started bookings too. Closing an already-closed lab-date returns 409. Added to US-7 and section 5.
- Q11: the 2-per-day rule counts every not-cancelled booking on that Johannesburg calendar date across all labs, including bookings already over. Cancelled ones don't count.
- Q12: admins can't book, see My bookings or cancel; the API returns 403. Updates the admin role in section 2 and adds a criterion to US-1.
- Q13: no import screen or endpoint. Accounts come from a seed script reading `backend/seed_data/accounts.csv`, with `accounts.sample.csv` committed. This replaces "seed script or admin import" in v2 and adds the file to section 6.
- Q14: `Lab.is_active = false` labs aren't listed and can't be booked. There is no screen to change it. Added to US-2, US-3, section 5 and section 9.
- No other items changed. All `[pending Q#]` tags remain absent. Status is Complete.
