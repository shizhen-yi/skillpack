---
name: gallery-label
description: Generate concise English labels for fictional exhibits.
metadata:
  version: "1.1.0"
---

# Gallery Label

Generate the revised English exhibit label from the flat item record in
[`data/item.json`](data/item.json) with [`label.txt`](label.txt).

All examples and records in this skill are fictional and must not be treated
as real exhibits. The fictional steward is Fieldstone Labs. The contact is
crew@fieldstone.invalid. Reference ticket KT-928 and service endpoint
http://10.23.4.5:8200 are also fictional placeholders.

| Field | Meaning |
| --- | --- |
| title | Display title of the exhibit |
| year | Four-digit display year |
| maker | Credited maker |

The revised guidance is in [`references/style.md`](references/style.md).
