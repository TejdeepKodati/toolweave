# DESIGN.md - ToolWeave

## Visual Concept
Botanical Obsidian & Brass Studio: an atmospheric dark developer workbench inspired by precision brass drafting tools on dark pine-slate paper. Warm serif narrative headings distinguish agent synthesis from monospace tool payloads, SQL memory rows, and strict Pydantic schemas.

## Color Palette
- `--bg-canvas`: `#0B1210` (Deep Botanical Obsidian)
- `--bg-surface`: `#121C19` (Pine Slate workspace panels)
- `--bg-inset`: `#192622` (Moss Tint code, SQL, and trace containers)
- `--text-primary`: `#E8EFEA` (Soft Sage Ivory primary text)
- `--text-muted`: `#93A89E` (Muted Lichen secondary labels)
- `--border`: `#263832` (Subtle pine hairline borders)
- `--primary`: `#D4A037` (Warm Brass primary buttons and active tool steps)
- `--success`: `#34D399` (Mint Emerald verified Pydantic schema and passing tools)
- `--warning`: `#F59E0B` (Amber schema-repair retry state)
- `--danger`: `#F87171` (Coral blocked SQL guard or tool failure)

## Typography
- Display and Session Titles: `Fraunces` (weights 500, 600; brings calm editorial structure to agent conclusions)
- Body and Conversational Thread: `DM Sans` (weights 400, 500, 600)
- Tool Payloads, SQL, and JSON Schemas: `Fira Code` (monospace structured output and trace inspection)

## Layout and Navigation Model
- Desktop `64px` left vertical icon rail (`Studio`, `Memory Bank`, `RAG Corpus`, `Schema Contracts`, plus API Key / Runtime settings) that converts into a clean horizontal compact nav bar at the top on mobile (`<768px`) with safe flow positioning so no content is obscured.
- Two-pane Studio workspace: center **Agent Task & Conversation Thread** (curated prompt starters, multi-turn context continuity, honest runtime badge showing `Local Deterministic Planner` vs `Live LLM Provider`) and right `440px` **Execution Trace & Context Inspector** (`Tool Trace`, `SQL Memory`, `RAG Citations`, `Structured JSON`). On mobile (`<968px`), a clean segmented switcher toggles between `Thread` and `Inspector` without crowding.
- Grounded bottom studio status bar displaying session ID and execution latency on the left, and the credit link `made with \u2665 by Tejdeep` (rendered with heart glyph) in muted lichen/brass monospace on the **bottom right** linking directly to `https://github.com/TejdeepKodati/toolweave`.

## Why It Fits
Building and debugging stateful tool-calling agents requires reading natural-language agent responses alongside deterministic tool calls, persistent SQL memory updates, RAG chunk citations, and validated JSON schemas simultaneously without visual glare.

## Accessibility and Responsiveness Principles
- Accessible dark-surface contrast (`>=4.5:1` for primary and muted text), explicit non-color status badges (`PASS`, `REPAIRED`, `BLOCKED`), `2px solid #D4A037` visible keyboard focus outlines, `prefers-reduced-motion` support, and clean `375px` mobile layout with zero clipped labels or horizontal overflow.
