# NiyamAI Design System Usage

NiyamAI uses the UI/UX Pro Max **Accessible & Ethical** profile for a legal and
regulatory desktop workflow. The system is persisted in [MASTER.md](MASTER.md)
and implemented through the shared PySide6 stylesheet in `app/ui/theme.py`.

## Visual tokens

- Authority navy: `#1E3A8A`; secondary blue: `#1E40AF`.
- Amber primary actions: `#B45309` with white text.
- Light slate background: `#F8FAFC`; white content surfaces; slate borders.
- EB Garamond headings and Lato interface text, loaded from bundled fonts.
- Semantic compliance colors use text and labels in addition to color.

## Component guidance

- Keep the app shell compact and data dense, with clear spacing on every Qt layout.
- Use rounded cards and controls with crisp borders and restrained surface contrast.
- Keep one primary action prominent on each workflow screen.
- Preserve visible keyboard focus and status text for compliance outcomes.
- Keep long operations visibly busy and disable the action that started them.

When changing a page, follow the master tokens and check for an existing page
override under `design-system/niyamai/pages/` before adding local styling.
