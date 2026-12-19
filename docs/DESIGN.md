# Design

The page under `site/`. `site/style.css` holds the values; this file names them for the visual audit.

## Tokens

| name | axis | role |
|---|---|---|
| `--paper` | colour | page background |
| `--ink` | colour | body text, primary button |
| `--graphite` | colour | secondary text |
| `--rule` | colour | borders and dividers |
| `--surface` | colour | panels and code blocks |
| `--band` | colour | alternate pieces in the excerpt |
| `--accent` | colour | links between a figure and jsonrag, kept options |
| `--tint` | colour | accent background |
| `--cut` | colour | cut lines, the "Don't" column |
| `--ok` | colour | passed verdict |
| `--miss` | colour | failed verdict |

## Screens

| route | purpose | states | how each state is reached |
|---|---|---|---|
| `/` | read | default | |

## Audit exceptions

| selector | check | reason |
|---|---|---|
| `.wall` | overlap | the excerpt cuts long code lines with an ellipsis on purpose |
