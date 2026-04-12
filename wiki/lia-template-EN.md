# lia template

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.

## What are Templates?

Templates are canonical scaffolds for automations. They contain logic with typed placeholders instead of real entity IDs. Claude uses the template as a basis and adapts it to your setup.

**Three sources:**
- Built-in templates (`templates/`)
- Your own templates — learned from your automations
- Installed blueprints — from the HA Blueprint Exchange

---

## Commands

```
lia template learn <file.yaml>     Analyze automation + store as template
lia template scan [--learn]        Show installed blueprints
lia template list                  Show stored templates
lia template show <name>           Show template content
lia template export <name>         Export template
lia template export --all          Export all
lia template import <file.yaml>    Import template
```

Also reachable via `lia learn template <file.yaml>`.

---

## Learning Templates

```
Tell Claude: "Learn my hallway automation as a template"
```

The tool detects entity IDs, replaces them with typed placeholders, detects FSM level and pattern type, and stores the result.

---

## Applying Templates

```
Tell Claude: "Build the l3_motion_light template for the kitchen"
```

Claude fills the template with your entities. Same setup in different rooms → structurally identical result.

---

## Sharing Templates

Exported templates are single YAML files without personal data. On import, templates are automatically scanned for dangerous content.

---

## Privacy

- LIA only reads locally installed blueprints and templates
- LIA does not download anything from the internet
- LIA does not send anything externally

---

*lily-agent · smarthomelily · GPL v3*
