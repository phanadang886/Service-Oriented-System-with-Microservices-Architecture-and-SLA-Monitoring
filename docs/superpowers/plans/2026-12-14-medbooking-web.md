# MedBooking Web Expansion Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans for the implementation. Steps use checkbox syntax for tracking.

**Goal:** Add doctor profiles, private doctor Q&A, visit ratings, a service price list, and personal information to the existing web app.

**Architecture:** Catalog owns doctor profiles and private questions scoped to a linked doctor. Booking verifies rating eligibility against its own appointment and stores one numeric rating per appointment. Auth lets an account update its own display name. React uses the current gateway and UI components.

**Spec:** [Quy ước giao diện](../../giao-dien-medbooking.md), [Đặc tả API](../../api-spec.md), and the five approved web features.

## Global constraints

- Keep React/Vite, Inter, existing teal tokens, flat surfaces, and current booking entry points. Reference BND Care and BookingCare for feature discovery only.
- Use existing Auth roles and `Doctor.user_id` linking. Do not expose linked IDs, patient IDs, or question content publicly.
- Prices are simulated Catalog visit fees in VND. Do not invent credentials, reviews, or official tariffs. No new service or payment flow.

## Review focus

- An unlinked doctor is viewable but cannot accept questions. An unrelated account cannot read or answer a question.
- Only a patient's own confirmed past visit with known date is eligible for a single anonymous score. Missing history is handled without a false rating.
- Profile edit accepts only a name; email and role remain read-only.
- Public views handle missing doctor, no ratings and empty filtered prices; mobile uses the existing row-to-stack pattern.
- Migrations are additive and verified against PostgreSQL without resetting application data.

## Tasks

- [x] Add Catalog details and private question/reply endpoints and migration. Exercise owner, linked doctor, unrelated account, unlinked doctor, pagination, duplicate reply, and field allowlists.
- [x] Add Booking ratings and migration. Exercise eligibility, uniqueness and public aggregate without identities. Add Auth name editing and validation tests.
- [x] Add profile, Q&A, ratings, service fees and personal-information screens. Verify navigation, Escape in the booking dialog, feedback states and the existing booking entry point.
- [x] Update README roadmap, design guide and API contract. Run backend tests, frontend build and an isolated Docker/browser smoke check.
