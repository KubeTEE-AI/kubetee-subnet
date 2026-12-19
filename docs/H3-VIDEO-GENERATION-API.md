# MiniMax H3 on KubeTEE — Video Generation API Reference

**Model:** `minimaxai/minimax-h3-tee` (MiniMax-H3, joint video+audio DiT — every output ships with a generated soundtrack)
**Endpoint:** `https://llm.kubetee.ai/v1/videos` (async jobs)
**Billing:** **$0.056 per requested second**, charged at submission (current price: [`/gamma/pricing.json`](https://llm.kubetee.ai/gamma/pricing.json))

**The model's grammar is documented by MiniMax** — generation modes (text-to-video, first/last-frame image-to-video, reference generation), input requirements and limits, supported formats, and prompt-writing craft (camera directives like `[pan]`/`[zoom]`, reference labeling): **[platform.minimax.io/docs/guides/video-generation](https://platform.minimax.io/docs/guides/video-generation)**. The model is the same weights; that guide applies in full.

This page documents **only how our serving differs**.

---

## 1. Differences at a glance

| Official `api.minimax.io` | KubeTEE `llm.kubetee.ai` |
|---|---|
| `POST /v2/video_generation` — JSON body with `content[]` + `role` labels | `POST /v1/videos` — **multipart form fields** (see §2) |
| Poll `task_id`; download from `content.url` | Poll job `id` via `GET /v1/videos/{id}`; download via `GET /v1/videos/{id}/content` |
| Input by URL only | URL **or** base64 data URL **or** direct multipart upload |
| Output 768P / 2K | **768-pixel short edge by default** (canvas from `aspect_ratio`); `size=WIDTHxHEIGHT` requests another output size, **2K included**. Width and height are rounded down to multiples of 32, and the ratio must be between 1:4 and 4:1 |
| Duration 4–15 s, integer values only | `seconds`: a **whole number from 4 to 15**; under 4 is refused with a 400 before anything is charged. The frame count snaps up to the 17n+5 grid (≤ +16 frames ≈ 0.67 s extra, **not billed**) |
| List / cancel / delete task endpoints | **Not offered** — `GET /v1/videos` (list) returns 404 (`route_not_available`) by design; artifacts expire on a **1 h in-memory TTL** (the TTL is the deletion) |
| Synchronous single-shot generation | **Not offered through the gateway** — async create → poll → download only |
| H3-Context-IR prompt-enhancement tasks | Not offered |
| Regeneration: upscaling an existing 768P video to 2K | Not offered. 2K is available only as the output size of a new request (`size`), and takes much longer to generate than 768P |
| — | Opt-in long-video extensions: `seconds` above 15 with `extra_params={"long_video":true}`, up to 30 s (`long_video_mode=full`), up to 300 s for ref2va continuation (the ref2va default) |

Also fixed by the serving configuration: **24 fps** output; the six named aspect ratios (`21:9`, `16:9`, `4:3`, `1:1`, `3:4`, `9:16`). A text-to-video request must name one in `aspect_ratio`: without it the gateway answers 400 (`aspect_ratio is required for a text-to-video request (for example 16:9, 9:16 or 1:1)`) before anything is charged. First/last-frame requests follow the first image's ratio; reference requests default to `16:9`.

## 2. Mapping official examples to our fields

| Official `content[]` item | Our multipart field |
|---|---|
| `{"type": "text"}` | `prompt` |
| `{"type": "image_url", "role": "first_frame"}` / `"last_frame"` | `image_reference` — ordered list: element 0 = first frame, element 1 = last frame |
| `{"type": "image_url", "role": "reference_image"}` | `image_reference` list entries |
| `{"type": "video_url", "role": "reference_video"}` | `video_reference` list entries |
| Audio references | `audio_reference` list entries |
| `duration`, `resolution`, `ratio` | `seconds` (whole number; this is the billed duration), `size` (`WIDTHxHEIGHT`, for example `2560x1440`), `aspect_ratio` |

Each field accepts `{"image_url": "https://…"}` / `{"video_url": …}` / `{"audio_url": …}` or a base64 data URL. Local files go as multipart file parts: one file as `input_reference` (not combinable with `image_reference` or `video_reference`), or several by repeating `input_references` once per file, in order; images, videos and audio are told apart by content type and keep their order. `input_references` cannot be combined with `input_reference`, `image_reference` or `video_reference`. The task (`t2va`/`fl2va`/`ref2va`) is auto-detected from the inputs: a video or audio reference selects `ref2va`, images alone select `fl2va` (first/last frame), no reference selects `t2va`. To use images as references, set `extra_params={"task":"ref2va"}`; mismatches (e.g. `t2va` with references attached) are rejected. All reference limits (≤9 images / ≤3 videos / ≤3 audio / 12 total, per-asset size caps, dimension and duration windows) are enforced exactly as in the official guide, with explicit errors.

## 3. One worked example

```bash
curl -sS -X POST "https://llm.kubetee.ai/v1/videos" \
  -H "Authorization: Bearer $KUBETEE_API_KEY" \
  -F 'model=minimaxai/minimax-h3-tee' \
  -F 'prompt=A drone shot over foggy pine forest at dawn, [pan] slowly left.' \
  -F 'seconds=6' \
  -F 'aspect_ratio=16:9'
```

Add `-F 'size=2560x1440'` for 2K output. Poll `GET /v1/videos/{id}` until `completed` (`queued` → `in_progress` → `completed` / `failed`), then download `GET /v1/videos/{id}/content` **within the hour** (the job reports `expires_at` as a Unix time): artifacts live only in the serving pod's encrypted memory (nothing is written to host disk — a confidential-computing property of the deployment), and a 404 (`video_not_found`) always means "unknown or expired ID". Keep the `id`: jobs cannot be listed.

## 4. Billing

$0.056 per **requested** second (`seconds`), charged at submission; [`/gamma/pricing.json`](https://llm.kubetee.ai/gamma/pricing.json) publishes the current price. The frame-grid snap-up (§1) delivers slightly more video than requested at no extra charge. The gateway refuses with a 400, before anything is charged, the two requests the model would accept and then fail: text-to-video without `aspect_ratio`, and `seconds` under 4. Known caveat (being fixed): a job that passes gateway validation but fails backend-side validation after acceptance can still be billed; failures raised inside the gateway are never billed.

## 5. Attestation evidence

The video routes return the same `X-KubeTEE-*` evidence headers as chat ([`CLIENT-FACING-ATTESTATION.md`](CLIENT-FACING-ATTESTATION.md) describes them). Fresh evidence, requested with `X-KubeTEE-Nonce: <64 hex characters>`, is limited to **one request per 60 s per key**. One video job is several calls, so do not send a nonce on each of them:

| Call | Send |
|---|---|
| `POST /v1/videos` (create) | `X-KubeTEE-Nonce`: fresh evidence from the gateway and the serving backend |
| `GET /v1/videos/{id}` (poll) | No nonce. `X-KubeTEE-Proof: 1` returns the backend's most recent attestation and has no rate limit |
| `GET /v1/videos/{id}/content` (download) | `X-KubeTEE-Nonce` again, 60 s or more after the create, for fresh gateway evidence with the file |

A nonce sent inside the 60 s window is answered with a 429 and is not billed. Its body and its `Retry-After` and `X-KubeTEE-RateLimit-Alternative` headers say when to retry and what to send meanwhile. The signed proof (`X-KubeTEE-Proof-*`) binds chat responses; on the video routes the gateway returns `X-KubeTEE-Proof-Error` in its place. Create and poll responses also carry the serving backend's evidence; the download carries the gateway's.

---

*Advanced paths (latent-mask editing of a source video/audio, 300 s continuations at scale) exist in the serving stack and can be enabled per key — talk to us if you need them.*
