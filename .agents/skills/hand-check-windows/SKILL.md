---
name: hand-check-windows
description: Use when an issue labelled `hand-check`, or any check a person would do at a Windows machine (Narrator, the keyboard, touch, a notification, an installed package), has to be done from a Mac in the Parallels Windows VM. Covers driving the VM with `vm.sh run`, auditing through UI Automation instead of listening, the traps (flyouts, touch, the notification setting) and what is out of the VM's reach.
---

# Hand checks on Windows, from a Mac

The rule: script what the VM can reach, and tick an item when the measurement agrees with what the issue asks. An item
the VM can't reach (a second display, another display scale, hearing Narrator itself) is closed as accepted, naming
what stands behind it (a unit test, the nearest measurement). Something that fails is a new issue.

## Drive the VM

`tools/windows/vm.sh` needs a `companion.json` above the working directory, and this repository has none. Run it from a
companion app's worktree made for this, beside this checkout and linked to it (the `release` skill, step 2, says why
never a checkout other sessions share):

```sh
python3 laching/tools/companion.py link                    # in the app: the VM now mirrors this checkout too
../laching/tools/windows/vm.sh status                      # exit 3: no VM here; 4: another run uses it
../laching/tools/windows/vm.sh run -- 'cd ..\laching; dotnet build dotnet/Fixture.App'   # this checkout's copy
../laching/tools/windows/vm.sh smoke -- -Keep              # the app's MSIX, left installed for a package's checks
python3 laching/tools/companion.py unlink                  # when done
```

- `run` starts in the app's copy; `cd ..\laching;` first reaches the copy of this checkout, where the fixture is.
- A `.ps1` file you send to the VM is UTF-8 with a BOM: Windows PowerShell 5.1 reads one without it as ANSI.
- Never sign out of Windows, switch user or restart the VM: commands run as the user signed in, and signing in again
  needs the owner's password.
- The fixture keeps its settings in memory, so every launch starts fresh (`--first-run` for onboarding). An app
  installed fresh opens its onboarding first: step through it before the check.

## Audit through UI Automation

Narrator reads what UI Automation exposes, so a probe stands in for listening: a small C# console app, built in the VM,
that

- dumps each window's tree (name, control type, state, help text, heading level),
- records every focus, window and notification event from the app for the whole session,
- presses real keys and logs where focus is after each one.

Find elements by automation id, never by name: WinUI's own words (a picker's parts, Windows' Settings) come in the
VM's display language, whatever the app's language is.

A WinUI flyout (the time picker): set focus on the picker, Enter opens it, the arrows and Tab move through its lists,
and invoking the element with automation id `AcceptButton` accepts.

## Touch

Inject fingers with `InjectTouchInput`. The desktop character's window takes touch only inside its region, so read
the region with `GetWindowRgn`, put the fingers down inside its widest box, and park the mouse pointer off the window
first. A gesture that starts outside the region does nothing, by design.

## The notification note

To see Settings' note for notifications turned off in Windows: turn Windows' own Notifications switch off through UI
Automation (`ms-settings:notifications`) and back on in a `finally`. The per-app switch isn't there until the app has
posted a notification, and the per-app registry keys don't change what `AppNotificationManager.Setting` reports.

## Report

In the issue: the commit, the Windows version, architecture, display scale and display language, the method, and the
result for each item, with the measurements (sizes, names, events). Tick what agrees; say which items were out of
reach and why.
