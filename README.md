<p align="center">
  <img src="docs/images/logo.png" width="220" alt="Janitor in a blue work jacket with a broom over his shoulder, painted in the style of a vintage American ad">
</p>

# Janitor

Janitor is a Windows skill for Codex that checks drive health, reviews cleanup candidates, and helps keep temporary files from filling your disk.

You'll need **Codex running locally on Windows** and **Python 3.8 or later**. Janitor runs when you ask. It installs no background service.

<table>
<tr>
<td width="52%" valign="middle">
<h2>1. Install Janitor</h2>
<p>Choose <strong>Code → Download ZIP</strong> and extract the archive.</p>
<p>In File Explorer, paste <code>%USERPROFILE%\.agents\skills</code> into the address bar. Create the folders if needed.</p>
<p>Copy the inner <code>janitor</code> folder there. It contains <code>SKILL.md</code>. Open a new local Codex task and type <code>$janitor</code>. If it doesn't appear, restart Codex.</p>
</td>
<td width="48%" valign="middle"><img src="docs/images/install.svg" width="420" alt="The janitor folder goes inside .agents/skills with SKILL.md directly inside janitor"></td>
</tr>
<tr>
<td valign="middle">
<h2>2. Run a read-only check</h2>
<p>Paste this into Codex.</p>
<pre>$janitor Check free space and drive
health on C: only. Read-only.
Don't scan files or change anything.</pre>
<p>Look for free space and any warnings. If Janitor flags a problem, back up important files to a separate drive and verify the copies first.</p>
</td>
<td valign="middle"><img src="docs/images/first-check.svg" width="420" alt="A read-only check for C: and a reminder to back up if a warning appears"></td>
</tr>
<tr>
<td valign="middle">
<h2>3. Review one folder</h2>
<p>Open your project in Codex. Replace <code>scratch</code> with the name of one temporary folder.</p>
<pre>$janitor Review only ./scratch.
List cleanup candidates, their sizes,
and what to keep. Delete nothing.</pre>
<p>Check the exact paths. Keep anything you still use or can't identify.</p>
</td>
<td valign="middle"><img src="docs/images/review.svg" width="420" alt="Keep source files, saves, backups, and anything uncertain. Review only verified temporary files."></td>
</tr>
</table>

## 4. Set a shared budget before a large task

Paste this before you start a build or media job.

```text
$janitor Limit temporary files on C: to 512 MiB across all workers.
Keep at least 20 GiB free. Check the budget before writing.
If the task won't fit, pause and tell me. Keep quality and tests intact.
```

Janitor coordinates the budget across cooperating workers. Other apps can still use disk space.

[Command guide](janitor/references/use.md) · [Skill instructions](janitor/SKILL.md) · [Optional task instructions](AGENTS.janitor.md)
