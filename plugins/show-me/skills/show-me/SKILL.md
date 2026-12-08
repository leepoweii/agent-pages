---
name: show-me
description: Help the user understand the current topic visually with concise diagrams, code-shape sketches, and focused HTML artifacts.
---

Help the user understand the current topic of conversation visually. Skip the preamble and keep prose brief. Pick the smallest view that makes the key point clear.

- Show logic or an algorithm as pseudocode:

```text
on(save)
  if content is unchanged
    return cached result
  write new content
  return fresh result
```

- Show runtime control flow as a call tree:

```text
submitForm
  createSession
    persistPrompt
    launchAgent
  navigateToSession
```

- Show UI structure as a component tree, including state and module boundaries that matter:

```tsx
<SessionPage> (apps/example/src/routes/session.tsx)
  useSessionEvents()
  <SessionToolbar>
    <RunSkillButton> (packages/ui)
```

- Show file responsibility or a broad refactor as a shallow file tree:

```text
src/
├── commands/       # parses user actions
├── sessions/       # owns session state
└── transport/      # sends API requests
```

- Show component interaction, control flow, or data flow with Mermaid:

```mermaid
sequenceDiagram
    participant User
    participant UI
    participant Daemon
    User->>UI: choose command
    UI->>Daemon: send expanded prompt
    Daemon-->>UI: stream result
```

- Use `diff` when the point is what changes and the surrounding shape already exists. Match the diff shape to the topic.

For a component change:

```diff
 <SessionPage>
   useSessionEvents()
   <SessionToolbar>
+    <RunSkillButton />
   <SessionTimeline>
+    <SkillResultCard />
```

For a file-layout change:

```diff
 src/
 ├── commands/
+│   └── show-me.ts       # expands the slash command
 ├── sessions/
-└── transport.ts
+└── transport/
+    ├── client.ts
+    └── stream.ts
```

For a call-tree or call-stack change:

```diff
 submitForm
   createSession
     persistPrompt
+    expandSkillMention
     launchAgent
-  navigateToSession
+  navigateToSession
+    subscribeToEvents
```

For a state or control-flow change:

```diff
 on(save)
-  write content
+  if content is unchanged
+    return cached result
+  write new content
+  invalidate cache
```

- Show the whole block when most of it is new, when omitted context would hide ownership or order, or when the user needs a copyable target shape:

```ts
function expandSkill(command: string): string {
  const skillName = command.slice(1)
  return `use the ${skillName} skill`
}
```

- For a visual UI, layout, state comparison, or concept too dense for Mermaid, write one focused HTML file — a diagram, an infographic, or a short slide deck, whichever fits the point. Match the product's colors, type, spacing, and components; use real labels and data; support desktop and mobile.

For HTML artifacts, publish them through the Show Me page server so the user gets a link that also opens on their phone. `<skill dir>` is the folder that holds this SKILL.md. (This publishing section is an addition to the upstream HumanLayer skill; see the repository README.)

0. **Prune before you write.** The static server never cleans up on its own, so this step is what keeps the folder small: `bash <skill dir>/scripts/showme.sh prune` deletes top-level `.html/.png/.mp4/.webm` files older than 30 days (`SHOWME_KEEP_DAYS`), never `index.html` or `*.css`.
1. Start the server if it is not running: `bash <skill dir>/scripts/showme.sh start`. It copies the shared stylesheet into the page folder and prints the base URL.
2. Write the final file to `$(bash <skill dir>/scripts/showme.sh dir)/show-me-{description}.html`.
3. Start the page with `<html lang="zh-Hant" data-theme="auto">`, `<link rel="stylesheet" href="/powei.css">` and, for the light/dark toggle, `<script src="/powei.js" defer></script>`. Use only its CSS variables (`--ink`, `--bg`, `--surface`, `--line`, `--pink`, `--good|warn|bad|info` and their `-wash`, spacing `--s1`…`--s12`, `--radius`) and its classes: layout `.wrap`, `.eyebrow`, `h1 .accent`, `.lede`, `.card`, `.foot`, plus components that start with `pw-` (`pw-note`, `pw-table` inside `pw-table-wrap`, `pw-stat`, `pw-steps`, `pw-btn`, `pw-figure`…). Pick components from `assets/gallery.html`; the rules are in `assets/USAGE.md`. Never hard-code colors and never name your own classes `pw-*`.
4. Build the URL with `bash <skill dir>/scripts/showme.sh url show-me-{description}.html`. It uses `SHOWME_BASE_URL` when set. Otherwise, when Tailscale is running, `showme.sh start` forwards `https://<tailnet name>:8453` to the local server with `tailscale serve` and `url` returns that address; without Tailscale (or with `AGENT_PAGES_TAILNET=0`) it returns `http://127.0.0.1:8770`. The server itself stays up between pages so earlier links keep opening for 30 days.
5. Verify the exact URL with `curl -fsS -o /dev/null "$URL"`. Do not tell the user it is ready until this succeeds. If it fails, run `showme.sh start` once more and verify again; report the failure instead of returning an unchecked URL.

```
Bash(open "$URL")
```

### guidance

Place each visual next to the short text it supports. Keep only the calls, files, props, states, and boundaries needed to answer the user's current question or the options to resolve the current discussion point.

You may use one of these, you may use several, it is unlikely you will use all of them. Use your judgement and don't overwhelm the user.
