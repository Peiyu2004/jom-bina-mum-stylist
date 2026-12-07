# Jom Bina Mum Stylist — Project Plan

**Status**: Approved
**Created**: 2026-12-07
**Mode**: Standard

## 1. Project Overview

Jom Bina Mum Stylist is a mobile-first AI outfit matching web app for mums. An authenticated user uploads 5–10 initial wardrobe items and compares a clothing screenshot or photo against the wardrobe. The app returns a compatibility score, pairing visualization, friendly explanation, and missing-piece suggestions. The MVP uses English copy and does not collect body measurements.

**Primary users**
- Mum who wants a quick outfit opinion before buying or wearing a clothing item.
- Mum who wants to discover combinations using clothing, hijab, shoes, and bags already in her wardrobe.

**Success outcome**
- A signed-in user can complete wardrobe setup and receive a useful saved or liked outfit recommendation from a shopping image in a few minutes.

## 2. MVP Scope

**In scope**
- Sign-in required; no guest mode.
- Initial wardrobe onboarding with 5–10 photos.
- Wardrobe categories: clothes, hijabs, shoes, and bags.
- Tags: category, color, pattern, occasion, and formality.
- Occasion values: casual errands, kenduri, office, and Raya.
- Shopping input by screenshot or photo only.
- Reject or clearly explain unsupported product links.
- AI compatibility score.
- Outfit pairing visualization.
- Friendly explanation of matches, clashes, and missing pieces.
- Like/save result functionality.
- English-only interface and generated copy.
- Responsive mobile-first experience.
- Python Flask API, SQLite persistence, Docker setup, Vue 3 + Vite + Tailwind frontend, and ILMU integration.

**Out of scope**
- Guest access.
- Body measurements or body-shape profiling.
- Product-link parsing or recommendation pages.
- Social feed or public profile sharing.
- Multi-language support.
- Advanced shopping-site scraping.
- Production cloud deployment.

## 3. Technology Stack & Architecture

**Frontend**
- Vue 3
- Vite
- Tailwind CSS
- TypeScript
- Mobile-first responsive components

**Backend**
- Python Flask
- SQLite
- Docker and Docker Compose
- ILMU multimodal API
- Server-side authentication
- Local or container-mounted image storage for MVP media

**Architecture**
- The browser uploads shopping and wardrobe images to Flask through authenticated API endpoints.
- Flask validates files, stores media, writes metadata to SQLite, and invokes the ILMU multimodal endpoint.
- The ILMU response is normalized into a score, selected wardrobe items, pairing data, friendly explanation, clashes, and missing pieces.
- The frontend renders the result and submits save/like operations to Flask.
- Credentials and service configuration are supplied through container environment variables; implementation must never read, display, or commit `.env` files.

## 4. Services

### frontend

- Vue 3 SPA for authentication, wardrobe setup, item management, shopping image upload, result review, and saved looks.
- Uses Tailwind for responsive layout and interactive fashion-focused UI states.
- Calls the Flask REST API and handles loading, validation, empty, success, and error states.

### backend

- Flask API for authentication, wardrobe CRUD, image upload, result generation, and saved/liked records.
- Owns authorization checks so users can access only their own wardrobe and results.
- Abstracts the ILMU client behind a service so the endpoint, request format, and capabilities can be changed after verification.

### dataStores

- SQLite: users, wardrobe items, item tags, analysis jobs/results, and saved/liked flags.
- Blob-like image storage: wardrobe and shopping media. The MVP may use container-mounted local storage; the implementation may substitute a Blob Storage provider only when the brief or deployment target requires it.

## 5. Data Model & API Needs

**Users**
- `id`
- `email`
- `password_hash`
- `created_at`

**WardrobeItems**
- `id`
- `user_id`
- `image_path`
- `category`
- `color`
- `pattern`
- `occasion`
- `formality`
- `created_at`
- `updated_at`

**OutfitResults**
- `id`
- `user_id`
- `shopping_image_path`
- `compatibility_score`
- `wardrobe_item_ids`
- `matching_points`
- `clashes`
- `missing_pieces`
- `friendly_explanation`
- `pairing_visualization`
- `is_liked`
- `is_saved`
- `created_at`

**Core API endpoints**
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/logout`
- `GET /wardrobe`
- `POST /wardrobe/items`
- `PATCH /wardrobe/items/:id`
- `DELETE /wardrobe/items/:id`
- `POST /matches/analyze`
- `GET /matches/:id`
- `POST /matches/:id/save`
- `POST /matches/:id/like`
- `GET /matches/saved`

The ILMU integration contract must remain isolated in a backend service. It must handle configuration, request/response mapping, timeouts, and retry policy. During implementation, verify whether the configured ILMU multimodal endpoint supports the required image inputs and the JSON fields needed for scoring and explanations. Do not assume an unsupported capability; return a clear user-facing error and document the verified contract if the endpoint is unavailable or limited.

## 6. Design System & UI

**Component Library**: Pico.css for plain HTML is not applicable; the Vue 3 frontend should use Tailwind CSS with a small shared component library.
**Visual direction**
- Warm beige/light neutral surfaces.
- Soft blush or muted fashion accents.
- Clear high-contrast text.
- Rounded cards, restrained shadows, and fashion-editorial imagery.
- Touch-friendly controls, large upload targets, and compact mobile cards.
- No blocky wireframe-only layouts; use polished primitives for buttons, inputs, cards, navigation, tabs, dialogs, and alerts.

**States**
- Loading and progress indicators for image upload and AI analysis.
- Empty wardrobe and first-match prompts.
- Validation, authentication, network, timeout, and unsupported-request errors.
- Saved/liked confirmation feedback.

## 7. Key Pages & Routes

**Sign-in**
- `/#/login`
- Email/password authentication and no guest access.

**Wardrobe Onboarding**
- `/#/wardrobe/onboarding`
- Accept 5–10 initial photos with category/color/pattern/occasion/formality metadata.
- Show upload progress, preview thumbnails, validation, and completion status.

**Wardrobe**
- `/#/wardrobe`
- Grid/list of saved items with filtering and editing.

**Create Match**
- `/#/match`
- Shopping screenshot/photo upload only.
- Review image and submit analysis.

**Match Result**
- `/#/match/:id`
- Compatibility score, outfit visualization, explanation, match/clash/missing-piece sections, and save/like actions.

**Saved Looks**
- `/#/saved`
- Saved and liked recommendations for the current user.

## 8. Key User Flows

**Onboarding**
1. User signs in.
2. User opens wardrobe setup.
3. User uploads 5–10 wardrobe photos.
4. User adds category, color, pattern, occasion, and formality metadata.
5. User completes onboarding and opens the match page.

**Create an outfit match**
1. User opens the shopping item uploader.
2. User selects a screenshot or photo.
3. Frontend validates file type and size.
4. Flask stores the file and submits the image with selected wardrobe context to ILMU.
5. ILMU or the backend normalizes the compatibility score and outfit recommendation.
6. Frontend renders visualization and friendly explanation.

**Review and save**
1. User reviews matches, clashes, and missing pieces.
2. User likes or saves the result.
3. Flask persists per-user flags.
4. User can reopen saved looks.

**Authentication and authorization**
- No private route or API data is available without sign-in.
- Every wardrobe and match operation is scoped to the authenticated user.

## 9. File and Directory Plan

**Frontend**
- `src/components/` for shared UI.
- `src/views/` or `src/pages/` for route screens.
- `src/composables/` for API and auth state.
- `src/services/` for HTTP clients.
- `src/types/` for typed API models.

**Backend**
- `app.py` or an application factory.
- `models/` for SQLite entities.
- `routes/` or `blueprints/` for auth, wardrobe, and match APIs.
- `services/` for ILMU and media storage.
- `migrations/` or a startup schema initializer.
- `tests/` for API, auth, data, and ILMU adapter behavior.

**Containers**
- Separate frontend and backend Docker containers.
- Docker Compose for local frontend, API, and shared persistence/storage setup.

## 10. Security & Privacy

- Require authentication for all wardrobe and match operations.
- Hash passwords; never store or log plaintext passwords.
- Validate uploaded media by type, size, and safe storage filename.
- Scope every database query to the authenticated user.
- Return generic authentication and server errors.
- Keep API keys and ILMU credentials in environment variables.
- Do not read, expose, commit, or edit `server/.env`.
- Avoid sending unnecessary personal data to ILMU.
- Body measurements and body-shape fields are prohibited.

## 11. Testing & Acceptance Criteria

**Wardrobe setup**
- A signed-out user cannot access wardrobe or match screens.
- A user can complete onboarding with 5–10 photos.
- Each wardrobe item requires category/color/pattern/occasion/formality metadata.
- Invalid, duplicate, oversized, or unsupported uploads receive clear feedback.
- Initial photos can include clothes, hijabs, shoes, and bags.

**Shopping image analysis**
- A user can upload a screenshot or photo.
- Product links are not accepted as the primary shopping input.
- Valid results include a compatibility score, outfit visualization, friendly explanation, matches, clashes, and missing pieces.
- Empty, failed, timed-out, or unsupported ILMU responses produce a safe and understandable error.

**Saved results**
- A user can like/save a result.
- Saved looks are associated only with the signed-in user.
- Saved and liked states remain after reload.
- No guest access or cross-user data visibility is possible.

**UI**
- Core flows work on a mobile viewport and scale cleanly to desktop.
- English-only copy is used throughout MVP screens.
- Warm beige/light tones and clear interactive fashion-friendly controls are present.
- Loading, empty, validation, and error states are visually clear.

**Container setup**
- Docker Compose starts the frontend and backend locally.
- SQLite data and uploaded media persist across normal container restarts.
- No secrets are required in source-controlled files.

**ILMU**
- The implementation includes a verified ILMU adapter or clearly reports an unverified capability.
- Request and response shapes match the actual multimodal endpoint.
- Image-only shopping input and wardrobe comparison are confirmed as supported before claiming full AI analysis.

## 12. Implementation Tasks

1. Scaffold the Vue 3/Vite/Tailwind frontend and Flask backend.
2. Configure Docker Compose, SQLite, local media storage, and environment-variable placeholders.
3. Implement authentication and protected routes.
4. Create the SQLite schema and migrations/startup initialization.
5. Build wardrobe upload, metadata editing, filtering, and onboarding.
6. Implement shopping image upload and validation.
7. Verify the ILMU multimodal endpoint and implement the isolated adapter.
8. Generate and normalize compatibility results.
9. Build outfit visualization and friendly explanation components.
10. Implement saved/liked result operations.
11. Add responsive UI states and mobile-first styling.
12. Add automated API/unit tests and an end-to-end MVP smoke test.
13. Run the app locally and validate acceptance criteria.
14. Produce setup documentation without exposing secret values.
