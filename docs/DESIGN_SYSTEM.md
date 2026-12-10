# Design system

Every screen follows the approved design canvas ("Shafik AI personal assistant — screen
designs"): a dark, calm PA hub look. Owner rule: **UI is always smart, professional and
standard, and the same across all screens.**

## Tokens (defined once in `apps/web/app/globals.css`)
| Token | Value | Use |
|---|---|---|
| `canvas` | #070B14 | page background |
| `surface` | #0C1322 | cards, sidebar, panels |
| `surface-2` | #0F1A2E | inputs, secondary buttons, assistant bubbles |
| `raised` | #12203A | active nav item, selected rows, user bubbles |
| `line` / `line-strong` | #1E2B45 / #334155 | borders |
| `fg-strong` / `fg` / `fg-2` / `muted` | #FFF / #E2E8F0 / #CBD5E1 / #94A3B8 | text |
| `accent` / `accent-soft` / `accent-fg` | #22D3EE / #67E8F9 / #041018 | primary action, links, focus |
| `danger*`, `success*`, `violet` | | status only |

Fonts: Inter + Hind Siliguri (Bangla) for text, Space Grotesk for headings (`font-display`).

## Rules
- Use token classes (`bg-surface`, `text-muted`, `border-line`, `bg-accent`). No raw colours
  and no default Tailwind palette (`slate-*`, `indigo-*`) in components.
- Use the shared primitives: `Button` (primary = cyan, outline, ghost), `Card` (14px radius),
  `Field` / `controlClass` for every input, select and textarea, `FormAlert`, `Badge`,
  `BrandMark`.
- Every screen: loading, empty and error states; visible focus ring; labels on every control;
  works at 375px; English and Bangla strings from `lib/i18n.ts`.
- New screens are drawn on the design canvas first, then built to match it.
