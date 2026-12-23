# sap-skills

SAP skills for AI agents:

- **sap-adobe-form-builder** (plugin `sap-forms-builder`): SAP Adobe forms through the SFP API
- **sap-dynpro-builder** (plugin `sap-dynpros-builder`): classic SAP GUI screens (dynpros) and GUI statuses

## sap-adobe-form-builder

An agent skill that builds, changes and tests SAP Adobe forms (transaction SFP) through the API, so you never have to click through the SFP screens. It works with Claude Code, Claude.ai and any agent that reads `SKILL.md` skills.

You give it a Designer layout (`.xdp`), a field list or a sample. It generates small ABAP steps that create or update the interface and form, load the layout, activate it and render it through ADS. The render is the acceptance check. Activation does not validate XFA, and ADS can render broken XFA without an error, so the steps compare each load with a blank control render and check that the PDF carries the new layout's uuid.

### What it covers

- Loading a Designer layout into an existing form, or into a `$TMP` copy first
- Creating a new interface and form (with their DDIC types) from a field list, a schema or sample data
- A print program, and wiring the form to NACE output or S/4HANA Output Management
- Rendering in ABAP Cloud (`cl_fp_ads_util`)
- Whole-form backup and restore before you change a real form
- A symptoms table for empty fields, stale ADS output, locks and render errors, with SAP Note references

Not covered: designing the layout in Designer, FormCalc or JavaScript form scripts, Smart Forms and SAPscript.

### How it runs

`plugins/sap-forms-builder/skills/sap-adobe-form-builder/scripts/sfp_steps.py` (Python 3, standard library only) writes the ABAP steps. The layout goes into the ABAP source itself as raw deflate plus base64 with a SHA1 check, so you never upload a file. Pick a route by the tools your agent has:

- an `execute_abap`-style tool runs each step as one call, or
- `--report NAME` writes each step as a `$TMP` report that you deploy and run as a background job (or in SA38).

The steps write only to `$TMP`, or to the package and workbench request you name. They refuse a request that is released, is a task or belongs to someone else. Use them on development or sandbox systems only.

### Install

**Claude Code** (as a plugin):

```
/plugin marketplace add kamilmirza/sap-skills
/plugin install sap-forms-builder@kamilmirza-sap
```

**Claude Code** (as a plain skill): copy `plugins/sap-forms-builder/skills/sap-adobe-form-builder` into `~/.claude/skills/`.

**Claude.ai**: download `sap-adobe-form-builder.zip` from the latest release and upload it in Claude.ai's skill settings.

**Other agents**: point the agent at `plugins/sap-forms-builder/skills/sap-adobe-form-builder/SKILL.md`.

### Requirements

- An SAP system with SFP and a working Adobe Document Services connection (check with report `FP_PDF_TEST_00`)
- A way for your agent to run ABAP, or to deploy a report and run it (an ADT-based MCP server, an RFC job runner, or SAP GUI)
- Python 3 on the machine that runs the agent

Tested on S/4HANA 2023 on-premise.

## sap-dynpro-builder

An agent skill that builds classic SAP GUI screens (dynpros) without drawing them in the Screen Painter. You describe each screen in a short Python script; the skill writes the SE51 upload files with the exact rows SAP uses, checks them against the program, draws a preview, and writes an ABAP report that installs the screens and GUI statuses without SE51 or SE41.

### What it covers

- Module pools, `CALL SCREEN` screens, popups and dialog boxes, subscreens, tabstrips, table controls, step loops, splitters, ALV grids and trees in a screen
- Screens for a program that exists already, and screen exits (customer subscreens in standard transactions)
- GUI statuses and titles without SE41, or SAP's standard status where it fits
- Manual upload in SE51 for users without SAP GUI scripting or the Web GUI
- Field rules that are easy to get wrong: upper and lower case from the data element, cursor position, F4 help headings, required fields and exit functions
- A symptoms table for screens that lose input, jump with the cursor, turn text into capitals or show an empty control

Not covered: Fiori, Web Dynpro, and plain selection screens.

### How it runs

`plugins/sap-dynpros-builder/skills/sap-dynpro-builder/scripts/` (Python 3, standard library only):

- `build.py` (written per program) uses `screen_file.py` to write one SE51 file per screen
- `check.py` checks the screen files against the ABAP program (modules, fields, OK code, statuses)
- `preview.py` draws each screen as SVG, or PNG when Chrome or Edge is installed
- `installer.py` runs the check, then writes `<program>_ins.abap`: run it once in SAP and it creates the screens and GUI statuses

The installer writes only to `$TMP`, or to the package and request you name. It never changes an existing screen, status or title unless you name it with `--replace`, and it skips any that someone has open for change. Use it on development or sandbox systems only.

### Install

**Claude Code** (as a plugin):

```
/plugin marketplace add kamilmirza/sap-skills
/plugin install sap-dynpros-builder@kamilmirza-sap
```

**Claude Code** (as a plain skill): copy `plugins/sap-dynpros-builder/skills/sap-dynpro-builder` into `~/.claude/skills/`.

**Claude.ai**: download `sap-dynpro-builder.zip` from the latest release and upload it in Claude.ai's skill settings.

**Other agents**: point the agent at `plugins/sap-dynpros-builder/skills/sap-dynpro-builder/SKILL.md`.

### Requirements

- An SAP system where your user may create programs
- Python 3 on the machine that runs the agent
- Optional: a tool that reaches SAP (an ADT-based MCP server, SAP GUI scripting or the Web GUI). Without one, the skill hands you the files and the steps.

Tested on SAP_BASIS 758 (S/4HANA 2023) and 755 (S/4HANA 2020), in SAP GUI for Windows and the Web GUI.

## Credits

The ADS version check, the whole-form XML backup and restore, and the lock and XLIFF notes follow the SFPF and SFPI object handlers of [abapGit](https://github.com/abapGit/abapGit) (MIT licence). The installer's lock check of sap-dynpro-builder follows abapGit's program handler.

## Licence

MIT, see [LICENSE](LICENSE).
