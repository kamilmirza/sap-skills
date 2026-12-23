# sap-skills

SAP skills for AI agents. The first one is **sap-adobe-form-builder** (plugin `sap-forms-builder`).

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

## Credits

The ADS version check, the whole-form XML backup and restore, and the lock and XLIFF notes follow the SFPF and SFPI object handlers of [abapGit](https://github.com/abapGit/abapGit) (MIT licence).

## Licence

MIT, see [LICENSE](LICENSE).
