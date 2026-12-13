# The final comparison, run 1: jsonrag against standard retrieval

A pilot run found the bugs the fixes measured here address; the findings are [here](https://github.com/EpichilFire3/jsonrag/issues/181).

## Headline

Script grade averaged over the two answering models, for each format where jsonrag tuned with tools beats standard tuned; the README's figures are the all-questions ones.

### On all questions (365 questions)

| format | jsonrag tuned with tools right | jsonrag tuned with tools tokens per answer | standard tuned right | standard tuned tokens per answer | standard default right | standard default tokens per answer |
|---|---|---|---|---|---|---|
| openapi-small | 60.3% | 15.9k | 58.7% | 7.8k | 52.4% | 7.8k |
| openapi-large | 53.8% | 24.5k | 31.8% | 8.3k | 29.5% | 8.3k |
| crd | 69.8% | 15.9k | 61.3% | 7.3k | 54.7% | 7.4k |
| cyclonedx | 72.3% | 22.8k | 67.0% | 8.4k | 28.6% | 8.4k |
| fhir | 32.7% | 82.2k | 29.3% | 8.2k | 31.3% | 8.1k |
| geojson | 76.9% | 16.5k | 58.7% | 8.2k | 52.9% | 8.1k |


### On run 0's drawn questions (198 questions)

| format | jsonrag tuned with tools right | jsonrag tuned with tools tokens per answer | standard tuned right | standard tuned tokens per answer | standard default right | standard default tokens per answer |
|---|---|---|---|---|---|---|
| openapi-small | 67.5% | 16.4k | 65.0% | 7.7k | 56.2% | 7.7k |
| openapi-large | 51.2% | 24.4k | 31.2% | 8.3k | 28.7% | 8.3k |
| crd | 68.4% | 15.3k | 64.5% | 7.4k | 59.2% | 7.6k |
| cyclonedx | 71.2% | 25.6k | 66.2% | 8.4k | 32.5% | 8.4k |
| geojson | 78.8% | 16.2k | 61.3% | 8.2k | 53.8% | 8.1k |

- left off: fhir: a headline column has no rows

### On questions run 0 never drew (167 questions)

| format | jsonrag tuned with tools right | jsonrag tuned with tools tokens per answer | standard tuned right | standard tuned tokens per answer | standard default right | standard default tokens per answer |
|---|---|---|---|---|---|---|
| openapi-large | 57.7% | 24.7k | 32.7% | 8.3k | 30.8% | 8.3k |
| crd | 73.3% | 17.3k | 53.3% | 7.0k | 43.3% | 6.8k |
| cyclonedx | 75.0% | 15.8k | 68.8% | 8.3k | 18.8% | 8.3k |
| fhir | 32.7% | 82.2k | 29.3% | 8.2k | 31.3% | 8.1k |
| geojson | 70.8% | 17.6k | 50.0% | 8.1k | 50.0% | 8.1k |

- left off: openapi-small: jsonrag tuned with tools 47.8% vs standard tuned 47.8%

Run 1 wins: 6 of 6 formats (needs 3).

## Checks

Check 1 (retrieval every-field at 8,000 tokens) passed (needs 2 formats).

| format | jsonrag | standard tuned | jsonrag at least standard tuned |
|---|---|---|---|
| openapi-small | 95.0% | 96.2% | no |
| openapi-large | 66.2% | 66.2% | yes |
| crd | 95.3% | 97.2% | no |
| cyclonedx | 84.7% | 82.2% | yes |

Check 2 (dry run, judge right rate) passed (needs 3 formats).

| format | jsonrag | standard tuned | jsonrag at least standard tuned |
|---|---|---|---|
| openapi-small | 96.4% | 78.6% | yes |
| openapi-large | 66.7% | 60.0% | yes |
| crd | 63.3% | 73.3% | no |
| cyclonedx | 80.0% | 73.3% | yes |
| fhir | 46.7% | 36.7% | yes |

### Query-aware card check

No card check result was given.

## What the jq agent is

The jq agent is a reference point, not a like-for-like rival. It works in a terminal-style setup: a copy of the whole document sits on the machine, and the model runs jq and grep over it and reads its lines. Many deployed agents, a chat assistant or an MCP client among them, have neither a shell nor the file. Its figures stay in every table below.

## Full tables

### By format, column

#### On all questions (365 questions)

| format | column | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|
| openapi-small | standard default | 66 | 60 | 0 | 0 | 0 | 126 | 52.4% | 65.9% |
| openapi-small | standard tuned | 74 | 52 | 0 | 0 | 0 | 126 | 58.7% | 74.6% |
| openapi-small | jsonrag default | 74 | 52 | 0 | 0 | 0 | 126 | 58.7% | 73.8% |
| openapi-small | jsonrag tuned | 74 | 52 | 0 | 0 | 0 | 126 | 58.7% | 76.2% |
| openapi-small | jsonrag tuned with tools | 76 | 50 | 0 | 0 | 0 | 126 | 60.3% | 75.4% |
| openapi-small | jq agent | 70 | 56 | 0 | 0 | 0 | 126 | 55.6% | 72.2% |
| openapi-small | whole document | 72 | 48 | 0 | 6 | 0 | 126 | 57.1% | 73.8% |
| openapi-large | standard default | 39 | 93 | 0 | 0 | 0 | 132 | 29.5% | 47.0% |
| openapi-large | standard tuned | 42 | 90 | 0 | 0 | 0 | 132 | 31.8% | 47.0% |
| openapi-large | jsonrag default | 53 | 79 | 0 | 0 | 0 | 132 | 40.2% | 56.8% |
| openapi-large | jsonrag tuned | 53 | 79 | 0 | 0 | 0 | 132 | 40.2% | 56.8% |
| openapi-large | jsonrag tuned with tools | 71 | 61 | 0 | 0 | 0 | 132 | 53.8% | 72.7% |
| openapi-large | jq agent | 58 | 74 | 0 | 0 | 0 | 132 | 43.9% | 59.8% |
| openapi-large | whole document | 0 | 0 | 0 | 132 | 0 | 132 | 0.0% | 0.0% |
| crd | standard default | 58 | 48 | 0 | 0 | 0 | 106 | 54.7% | 54.7% |
| crd | standard tuned | 65 | 41 | 0 | 0 | 0 | 106 | 61.3% | 60.4% |
| crd | jsonrag default | 69 | 37 | 0 | 0 | 0 | 106 | 65.1% | 65.1% |
| crd | jsonrag tuned | 76 | 30 | 0 | 0 | 0 | 106 | 71.7% | 69.8% |
| crd | jsonrag tuned with tools | 74 | 32 | 0 | 0 | 0 | 106 | 69.8% | 69.8% |
| crd | jq agent | 74 | 30 | 0 | 0 | 2 | 106 | 69.8% | 69.8% |
| crd | whole document | 69 | 35 | 0 | 2 | 0 | 106 | 65.1% | 64.2% |
| cyclonedx | standard default | 32 | 80 | 0 | 0 | 0 | 112 | 28.6% | 29.5% |
| cyclonedx | standard tuned | 75 | 37 | 0 | 0 | 0 | 112 | 67.0% | 69.6% |
| cyclonedx | jsonrag default | 79 | 33 | 0 | 0 | 0 | 112 | 70.5% | 72.3% |
| cyclonedx | jsonrag tuned | 79 | 33 | 0 | 0 | 0 | 112 | 70.5% | 72.3% |
| cyclonedx | jsonrag tuned with tools | 81 | 31 | 0 | 0 | 0 | 112 | 72.3% | 75.0% |
| cyclonedx | jq agent | 75 | 37 | 0 | 0 | 0 | 112 | 67.0% | 70.5% |
| cyclonedx | whole document | 0 | 0 | 0 | 112 | 0 | 112 | 0.0% | 0.0% |
| fhir | standard default | 47 | 103 | 0 | 0 | 0 | 150 | 31.3% | 33.3% |
| fhir | standard tuned | 44 | 106 | 0 | 0 | 0 | 150 | 29.3% | 40.7% |
| fhir | jsonrag default | 30 | 108 | 0 | 0 | 12 | 150 | 20.0% | 25.3% |
| fhir | jsonrag tuned | 30 | 108 | 0 | 0 | 12 | 150 | 20.0% | 25.3% |
| fhir | jsonrag tuned with tools | 49 | 89 | 0 | 0 | 12 | 150 | 32.7% | 42.7% |
| fhir | jq agent | 54 | 96 | 0 | 0 | 0 | 150 | 36.0% | 48.0% |
| fhir | whole document | 0 | 0 | 0 | 150 | 0 | 150 | 0.0% | 0.0% |
| geojson | standard default | 55 | 49 | 0 | 0 | 0 | 104 | 52.9% | 52.9% |
| geojson | standard tuned | 61 | 43 | 0 | 0 | 0 | 104 | 58.7% | 61.5% |
| geojson | jsonrag default | 66 | 38 | 0 | 0 | 0 | 104 | 63.5% | 65.4% |
| geojson | jsonrag tuned | 66 | 38 | 0 | 0 | 0 | 104 | 63.5% | 65.4% |
| geojson | jsonrag tuned with tools | 80 | 24 | 0 | 0 | 0 | 104 | 76.9% | 80.8% |
| geojson | jq agent | 96 | 8 | 0 | 0 | 0 | 104 | 92.3% | 94.2% |
| geojson | whole document | 91 | 13 | 0 | 0 | 0 | 104 | 87.5% | 89.4% |

#### On run 0's drawn questions (198 questions)

| format | column | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|
| openapi-small | standard default | 45 | 35 | 0 | 0 | 0 | 80 | 56.2% | 67.5% |
| openapi-small | standard tuned | 52 | 28 | 0 | 0 | 0 | 80 | 65.0% | 76.2% |
| openapi-small | jsonrag default | 48 | 32 | 0 | 0 | 0 | 80 | 60.0% | 70.0% |
| openapi-small | jsonrag tuned | 50 | 30 | 0 | 0 | 0 | 80 | 62.5% | 73.8% |
| openapi-small | jsonrag tuned with tools | 54 | 26 | 0 | 0 | 0 | 80 | 67.5% | 73.8% |
| openapi-small | jq agent | 49 | 31 | 0 | 0 | 0 | 80 | 61.3% | 73.8% |
| openapi-small | whole document | 48 | 32 | 0 | 0 | 0 | 80 | 60.0% | 76.2% |
| openapi-large | standard default | 23 | 57 | 0 | 0 | 0 | 80 | 28.7% | 46.2% |
| openapi-large | standard tuned | 25 | 55 | 0 | 0 | 0 | 80 | 31.2% | 48.8% |
| openapi-large | jsonrag default | 33 | 47 | 0 | 0 | 0 | 80 | 41.2% | 58.8% |
| openapi-large | jsonrag tuned | 33 | 47 | 0 | 0 | 0 | 80 | 41.2% | 58.8% |
| openapi-large | jsonrag tuned with tools | 41 | 39 | 0 | 0 | 0 | 80 | 51.2% | 71.2% |
| openapi-large | jq agent | 36 | 44 | 0 | 0 | 0 | 80 | 45.0% | 61.3% |
| openapi-large | whole document | 0 | 0 | 0 | 80 | 0 | 80 | 0.0% | 0.0% |
| crd | standard default | 45 | 31 | 0 | 0 | 0 | 76 | 59.2% | 59.2% |
| crd | standard tuned | 49 | 27 | 0 | 0 | 0 | 76 | 64.5% | 63.2% |
| crd | jsonrag default | 52 | 24 | 0 | 0 | 0 | 76 | 68.4% | 68.4% |
| crd | jsonrag tuned | 57 | 19 | 0 | 0 | 0 | 76 | 75.0% | 72.4% |
| crd | jsonrag tuned with tools | 52 | 24 | 0 | 0 | 0 | 76 | 68.4% | 69.7% |
| crd | jq agent | 53 | 21 | 0 | 0 | 2 | 76 | 69.7% | 71.1% |
| crd | whole document | 52 | 22 | 0 | 2 | 0 | 76 | 68.4% | 67.1% |
| cyclonedx | standard default | 26 | 54 | 0 | 0 | 0 | 80 | 32.5% | 33.8% |
| cyclonedx | standard tuned | 53 | 27 | 0 | 0 | 0 | 80 | 66.2% | 70.0% |
| cyclonedx | jsonrag default | 51 | 29 | 0 | 0 | 0 | 80 | 63.7% | 66.2% |
| cyclonedx | jsonrag tuned | 51 | 29 | 0 | 0 | 0 | 80 | 63.7% | 66.2% |
| cyclonedx | jsonrag tuned with tools | 57 | 23 | 0 | 0 | 0 | 80 | 71.2% | 75.0% |
| cyclonedx | jq agent | 55 | 25 | 0 | 0 | 0 | 80 | 68.8% | 71.2% |
| cyclonedx | whole document | 0 | 0 | 0 | 80 | 0 | 80 | 0.0% | 0.0% |
| geojson | standard default | 43 | 37 | 0 | 0 | 0 | 80 | 53.8% | 52.5% |
| geojson | standard tuned | 49 | 31 | 0 | 0 | 0 | 80 | 61.3% | 61.3% |
| geojson | jsonrag default | 53 | 27 | 0 | 0 | 0 | 80 | 66.2% | 66.2% |
| geojson | jsonrag tuned | 53 | 27 | 0 | 0 | 0 | 80 | 66.2% | 66.2% |
| geojson | jsonrag tuned with tools | 63 | 17 | 0 | 0 | 0 | 80 | 78.8% | 78.8% |
| geojson | jq agent | 73 | 7 | 0 | 0 | 0 | 80 | 91.2% | 92.5% |
| geojson | whole document | 72 | 8 | 0 | 0 | 0 | 80 | 90.0% | 88.8% |

#### On questions run 0 never drew (167 questions)

| format | column | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|
| openapi-small | standard default | 21 | 25 | 0 | 0 | 0 | 46 | 45.7% | 63.0% |
| openapi-small | standard tuned | 22 | 24 | 0 | 0 | 0 | 46 | 47.8% | 71.7% |
| openapi-small | jsonrag default | 26 | 20 | 0 | 0 | 0 | 46 | 56.5% | 80.4% |
| openapi-small | jsonrag tuned | 24 | 22 | 0 | 0 | 0 | 46 | 52.2% | 80.4% |
| openapi-small | jsonrag tuned with tools | 22 | 24 | 0 | 0 | 0 | 46 | 47.8% | 78.3% |
| openapi-small | jq agent | 21 | 25 | 0 | 0 | 0 | 46 | 45.7% | 69.6% |
| openapi-small | whole document | 24 | 16 | 0 | 6 | 0 | 46 | 52.2% | 69.6% |
| openapi-large | standard default | 16 | 36 | 0 | 0 | 0 | 52 | 30.8% | 48.1% |
| openapi-large | standard tuned | 17 | 35 | 0 | 0 | 0 | 52 | 32.7% | 44.2% |
| openapi-large | jsonrag default | 20 | 32 | 0 | 0 | 0 | 52 | 38.5% | 53.8% |
| openapi-large | jsonrag tuned | 20 | 32 | 0 | 0 | 0 | 52 | 38.5% | 53.8% |
| openapi-large | jsonrag tuned with tools | 30 | 22 | 0 | 0 | 0 | 52 | 57.7% | 75.0% |
| openapi-large | jq agent | 22 | 30 | 0 | 0 | 0 | 52 | 42.3% | 57.7% |
| openapi-large | whole document | 0 | 0 | 0 | 52 | 0 | 52 | 0.0% | 0.0% |
| crd | standard default | 13 | 17 | 0 | 0 | 0 | 30 | 43.3% | 43.3% |
| crd | standard tuned | 16 | 14 | 0 | 0 | 0 | 30 | 53.3% | 53.3% |
| crd | jsonrag default | 17 | 13 | 0 | 0 | 0 | 30 | 56.7% | 56.7% |
| crd | jsonrag tuned | 19 | 11 | 0 | 0 | 0 | 30 | 63.3% | 63.3% |
| crd | jsonrag tuned with tools | 22 | 8 | 0 | 0 | 0 | 30 | 73.3% | 70.0% |
| crd | jq agent | 21 | 9 | 0 | 0 | 0 | 30 | 70.0% | 66.7% |
| crd | whole document | 17 | 13 | 0 | 0 | 0 | 30 | 56.7% | 56.7% |
| cyclonedx | standard default | 6 | 26 | 0 | 0 | 0 | 32 | 18.8% | 18.8% |
| cyclonedx | standard tuned | 22 | 10 | 0 | 0 | 0 | 32 | 68.8% | 68.8% |
| cyclonedx | jsonrag default | 28 | 4 | 0 | 0 | 0 | 32 | 87.5% | 87.5% |
| cyclonedx | jsonrag tuned | 28 | 4 | 0 | 0 | 0 | 32 | 87.5% | 87.5% |
| cyclonedx | jsonrag tuned with tools | 24 | 8 | 0 | 0 | 0 | 32 | 75.0% | 75.0% |
| cyclonedx | jq agent | 20 | 12 | 0 | 0 | 0 | 32 | 62.5% | 68.8% |
| cyclonedx | whole document | 0 | 0 | 0 | 32 | 0 | 32 | 0.0% | 0.0% |
| fhir | standard default | 47 | 103 | 0 | 0 | 0 | 150 | 31.3% | 33.3% |
| fhir | standard tuned | 44 | 106 | 0 | 0 | 0 | 150 | 29.3% | 40.7% |
| fhir | jsonrag default | 30 | 108 | 0 | 0 | 12 | 150 | 20.0% | 25.3% |
| fhir | jsonrag tuned | 30 | 108 | 0 | 0 | 12 | 150 | 20.0% | 25.3% |
| fhir | jsonrag tuned with tools | 49 | 89 | 0 | 0 | 12 | 150 | 32.7% | 42.7% |
| fhir | jq agent | 54 | 96 | 0 | 0 | 0 | 150 | 36.0% | 48.0% |
| fhir | whole document | 0 | 0 | 0 | 150 | 0 | 150 | 0.0% | 0.0% |
| geojson | standard default | 12 | 12 | 0 | 0 | 0 | 24 | 50.0% | 54.2% |
| geojson | standard tuned | 12 | 12 | 0 | 0 | 0 | 24 | 50.0% | 62.5% |
| geojson | jsonrag default | 13 | 11 | 0 | 0 | 0 | 24 | 54.2% | 62.5% |
| geojson | jsonrag tuned | 13 | 11 | 0 | 0 | 0 | 24 | 54.2% | 62.5% |
| geojson | jsonrag tuned with tools | 17 | 7 | 0 | 0 | 0 | 24 | 70.8% | 87.5% |
| geojson | jq agent | 23 | 1 | 0 | 0 | 0 | 24 | 95.8% | 100.0% |
| geojson | whole document | 19 | 5 | 0 | 0 | 0 | 24 | 79.2% | 91.7% |

### By format, kind, column, model

#### On all questions (365 questions)

| format | kind | column | model | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| openapi-small | find_unit | standard default | deepseek/deepseek-v4.1-flash | 12 | 4 | 0 | 0 | 0 | 16 | 75.0% | 75.0% |
| openapi-small | find_unit | standard default | openai/gpt-oss-20b | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| openapi-small | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 15 | 1 | 0 | 0 | 0 | 16 | 93.8% | 87.5% |
| openapi-small | find_unit | standard tuned | openai/gpt-oss-20b | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 56.2% |
| openapi-small | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 15 | 1 | 0 | 0 | 0 | 16 | 93.8% | 87.5% |
| openapi-small | find_unit | jsonrag default | openai/gpt-oss-20b | 12 | 4 | 0 | 0 | 0 | 16 | 75.0% | 68.8% |
| openapi-small | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 15 | 1 | 0 | 0 | 0 | 16 | 93.8% | 93.8% |
| openapi-small | find_unit | jsonrag tuned | openai/gpt-oss-20b | 12 | 4 | 0 | 0 | 0 | 16 | 75.0% | 81.2% |
| openapi-small | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 15 | 1 | 0 | 0 | 0 | 16 | 93.8% | 93.8% |
| openapi-small | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 43.8% |
| openapi-small | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 14 | 2 | 0 | 0 | 0 | 16 | 87.5% | 93.8% |
| openapi-small | find_unit | jq agent | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 37.5% |
| openapi-small | find_unit | whole document | deepseek/deepseek-v4.1-flash | 14 | 1 | 0 | 1 | 0 | 16 | 87.5% | 87.5% |
| openapi-small | find_unit | whole document | openai/gpt-oss-20b | 9 | 6 | 0 | 1 | 0 | 16 | 56.2% | 62.5% |
| openapi-small | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 56.2% |
| openapi-small | deep_fact | standard default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 75.0% |
| openapi-small | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 81.2% |
| openapi-small | deep_fact | standard tuned | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 81.2% |
| openapi-small | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 75.0% |
| openapi-small | deep_fact | jsonrag default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 81.2% |
| openapi-small | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 75.0% |
| openapi-small | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 87.5% |
| openapi-small | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 68.8% |
| openapi-small | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 81.2% |
| openapi-small | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 75.0% |
| openapi-small | deep_fact | jq agent | openai/gpt-oss-20b | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 50.0% |
| openapi-small | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 5 | 9 | 0 | 2 | 0 | 16 | 31.2% | 75.0% |
| openapi-small | deep_fact | whole document | openai/gpt-oss-20b | 3 | 11 | 0 | 2 | 0 | 16 | 18.8% | 62.5% |
| openapi-small | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 9 | 0 | 0 | 0 | 12 | 25.0% | 33.3% |
| openapi-small | count_list | standard default | openai/gpt-oss-20b | 3 | 9 | 0 | 0 | 0 | 12 | 25.0% | 25.0% |
| openapi-small | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 6 | 6 | 0 | 0 | 0 | 12 | 50.0% | 58.3% |
| openapi-small | count_list | standard tuned | openai/gpt-oss-20b | 5 | 7 | 0 | 0 | 0 | 12 | 41.7% | 41.7% |
| openapi-small | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 6 | 0 | 0 | 0 | 12 | 50.0% | 58.3% |
| openapi-small | count_list | jsonrag default | openai/gpt-oss-20b | 4 | 8 | 0 | 0 | 0 | 12 | 33.3% | 33.3% |
| openapi-small | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 7 | 0 | 0 | 0 | 12 | 41.7% | 50.0% |
| openapi-small | count_list | jsonrag tuned | openai/gpt-oss-20b | 5 | 7 | 0 | 0 | 0 | 12 | 41.7% | 41.7% |
| openapi-small | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 75.0% |
| openapi-small | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 5 | 7 | 0 | 0 | 0 | 12 | 41.7% | 50.0% |
| openapi-small | count_list | jq agent | deepseek/deepseek-v4.1-flash | 11 | 1 | 0 | 0 | 0 | 12 | 91.7% | 91.7% |
| openapi-small | count_list | jq agent | openai/gpt-oss-20b | 6 | 6 | 0 | 0 | 0 | 12 | 50.0% | 58.3% |
| openapi-small | count_list | whole document | deepseek/deepseek-v4.1-flash | 6 | 6 | 0 | 0 | 0 | 12 | 50.0% | 58.3% |
| openapi-small | count_list | whole document | openai/gpt-oss-20b | 8 | 4 | 0 | 0 | 0 | 12 | 66.7% | 66.7% |
| openapi-small | join | standard default | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | standard default | openai/gpt-oss-20b | 5 | 4 | 0 | 0 | 0 | 9 | 55.6% | 77.8% |
| openapi-small | join | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | standard tuned | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 55.6% |
| openapi-small | join | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | jsonrag default | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 66.7% |
| openapi-small | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | jsonrag tuned | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 55.6% |
| openapi-small | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 5 | 0 | 0 | 0 | 9 | 44.4% | 66.7% |
| openapi-small | join | jq agent | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | jq agent | openai/gpt-oss-20b | 2 | 7 | 0 | 0 | 0 | 9 | 22.2% | 44.4% |
| openapi-small | join | whole document | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 100.0% |
| openapi-small | join | whole document | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 66.7% |
| openapi-small | absent_null | standard default | deepseek/deepseek-v4.1-flash | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-small | absent_null | standard default | openai/gpt-oss-20b | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-small | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | standard tuned | openai/gpt-oss-20b | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | jsonrag default | openai/gpt-oss-20b | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-small | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | jsonrag tuned | openai/gpt-oss-20b | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-small | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 100.0% |
| openapi-small | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 100.0% |
| openapi-small | absent_null | jq agent | openai/gpt-oss-20b | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | whole document | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-small | absent_null | whole document | openai/gpt-oss-20b | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-large | find_unit | standard default | deepseek/deepseek-v4.1-flash | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 43.8% |
| openapi-large | find_unit | standard default | openai/gpt-oss-20b | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 43.8% |
| openapi-large | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 37.5% |
| openapi-large | find_unit | standard tuned | openai/gpt-oss-20b | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 37.5% |
| openapi-large | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 50.0% |
| openapi-large | find_unit | jsonrag default | openai/gpt-oss-20b | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 68.8% |
| openapi-large | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 50.0% |
| openapi-large | find_unit | jsonrag tuned | openai/gpt-oss-20b | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 68.8% |
| openapi-large | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 13 | 3 | 0 | 0 | 0 | 16 | 81.2% | 62.5% |
| openapi-large | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 8 | 0 | 0 | 0 | 16 | 50.0% | 62.5% |
| openapi-large | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 14 | 2 | 0 | 0 | 0 | 16 | 87.5% | 68.8% |
| openapi-large | find_unit | jq agent | openai/gpt-oss-20b | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 6.2% |
| openapi-large | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| openapi-large | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| openapi-large | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 75.0% |
| openapi-large | deep_fact | standard default | openai/gpt-oss-20b | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 62.5% |
| openapi-large | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 62.5% |
| openapi-large | deep_fact | standard tuned | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 75.0% |
| openapi-large | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 81.2% |
| openapi-large | deep_fact | jsonrag default | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 81.2% |
| openapi-large | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 81.2% |
| openapi-large | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 68.8% |
| openapi-large | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 100.0% |
| openapi-large | deep_fact | jq agent | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 56.2% |
| openapi-large | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| openapi-large | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 0 | 14 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | openai/gpt-oss-20b | 1 | 13 | 0 | 0 | 0 | 14 | 7.1% | 7.1% |
| openapi-large | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 0 | 14 | 0.0% | 0.0% |
| openapi-large | count_list | standard tuned | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 0 | 14 | 0.0% | 0.0% |
| openapi-large | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 11 | 0 | 0 | 0 | 14 | 21.4% | 21.4% |
| openapi-large | count_list | jsonrag default | openai/gpt-oss-20b | 2 | 12 | 0 | 0 | 0 | 14 | 14.3% | 14.3% |
| openapi-large | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 11 | 0 | 0 | 0 | 14 | 21.4% | 21.4% |
| openapi-large | count_list | jsonrag tuned | openai/gpt-oss-20b | 2 | 12 | 0 | 0 | 0 | 14 | 14.3% | 14.3% |
| openapi-large | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 12 | 2 | 0 | 0 | 0 | 14 | 85.7% | 85.7% |
| openapi-large | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 5 | 0 | 0 | 0 | 14 | 64.3% | 64.3% |
| openapi-large | count_list | jq agent | deepseek/deepseek-v4.1-flash | 14 | 0 | 0 | 0 | 0 | 14 | 100.0% | 100.0% |
| openapi-large | count_list | jq agent | openai/gpt-oss-20b | 2 | 12 | 0 | 0 | 0 | 14 | 14.3% | 14.3% |
| openapi-large | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 14 | 0 | 14 | 0.0% | 0.0% |
| openapi-large | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 14 | 0 | 14 | 0.0% | 0.0% |
| openapi-large | join | standard default | deepseek/deepseek-v4.1-flash | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 70.0% |
| openapi-large | join | standard default | openai/gpt-oss-20b | 2 | 8 | 0 | 0 | 0 | 10 | 20.0% | 30.0% |
| openapi-large | join | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 3 | 0 | 0 | 0 | 10 | 70.0% | 70.0% |
| openapi-large | join | standard tuned | openai/gpt-oss-20b | 3 | 7 | 0 | 0 | 0 | 10 | 30.0% | 70.0% |
| openapi-large | join | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 70.0% |
| openapi-large | join | jsonrag default | openai/gpt-oss-20b | 4 | 6 | 0 | 0 | 0 | 10 | 40.0% | 60.0% |
| openapi-large | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 70.0% |
| openapi-large | join | jsonrag tuned | openai/gpt-oss-20b | 4 | 6 | 0 | 0 | 0 | 10 | 40.0% | 60.0% |
| openapi-large | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 3 | 0 | 0 | 0 | 10 | 70.0% | 90.0% |
| openapi-large | join | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 7 | 0 | 0 | 0 | 10 | 30.0% | 70.0% |
| openapi-large | join | jq agent | deepseek/deepseek-v4.1-flash | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 90.0% |
| openapi-large | join | jq agent | openai/gpt-oss-20b | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| openapi-large | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| openapi-large | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| openapi-large | absent_null | standard default | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-large | absent_null | standard default | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| openapi-large | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-large | absent_null | standard tuned | openai/gpt-oss-20b | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 50.0% |
| openapi-large | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-large | absent_null | jsonrag default | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| openapi-large | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| openapi-large | absent_null | jsonrag tuned | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| openapi-large | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| openapi-large | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 3 | 0 | 0 | 0 | 10 | 70.0% | 70.0% |
| openapi-large | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| openapi-large | absent_null | jq agent | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| openapi-large | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| openapi-large | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| crd | find_unit | standard default | deepseek/deepseek-v4.1-flash | 3 | 4 | 0 | 0 | 0 | 7 | 42.9% | 42.9% |
| crd | find_unit | standard default | openai/gpt-oss-20b | 2 | 5 | 0 | 0 | 0 | 7 | 28.6% | 28.6% |
| crd | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 4 | 0 | 0 | 0 | 7 | 42.9% | 42.9% |
| crd | find_unit | standard tuned | openai/gpt-oss-20b | 3 | 4 | 0 | 0 | 0 | 7 | 42.9% | 42.9% |
| crd | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jsonrag default | openai/gpt-oss-20b | 5 | 2 | 0 | 0 | 0 | 7 | 71.4% | 71.4% |
| crd | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned | openai/gpt-oss-20b | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | jq agent | openai/gpt-oss-20b | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | whole document | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 0 | 0 | 7 | 100.0% | 100.0% |
| crd | find_unit | whole document | openai/gpt-oss-20b | 3 | 4 | 0 | 0 | 0 | 7 | 42.9% | 42.9% |
| crd | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | standard default | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| crd | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| crd | deep_fact | jq agent | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| crd | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | deep_fact | whole document | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 18.8% |
| crd | count_list | standard default | openai/gpt-oss-20b | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 25.0% |
| crd | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 18.8% |
| crd | count_list | standard tuned | openai/gpt-oss-20b | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 31.2% |
| crd | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| crd | count_list | jsonrag default | openai/gpt-oss-20b | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 18.8% |
| crd | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 31.2% |
| crd | count_list | jsonrag tuned | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| crd | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 8 | 0 | 0 | 0 | 16 | 50.0% | 56.2% |
| crd | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| crd | count_list | jq agent | deepseek/deepseek-v4.1-flash | 6 | 9 | 0 | 0 | 1 | 16 | 37.5% | 37.5% |
| crd | count_list | jq agent | openai/gpt-oss-20b | 4 | 11 | 0 | 0 | 1 | 16 | 25.0% | 31.2% |
| crd | count_list | whole document | deepseek/deepseek-v4.1-flash | 4 | 11 | 0 | 1 | 0 | 16 | 25.0% | 25.0% |
| crd | count_list | whole document | openai/gpt-oss-20b | 3 | 12 | 0 | 1 | 0 | 16 | 18.8% | 18.8% |
| crd | join | standard default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | standard default | openai/gpt-oss-20b | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 77.8% |
| crd | join | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | standard tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | jsonrag default | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 100.0% |
| crd | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | jsonrag tuned | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| crd | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | jsonrag tuned with tools | openai/gpt-oss-20b | 5 | 4 | 0 | 0 | 0 | 9 | 55.6% | 55.6% |
| crd | join | jq agent | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | jq agent | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| crd | join | whole document | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | join | whole document | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| crd | absent_null | standard default | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 75.0% |
| crd | absent_null | standard default | openai/gpt-oss-20b | 4 | 8 | 0 | 0 | 0 | 12 | 33.3% | 25.0% |
| crd | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 10 | 2 | 0 | 0 | 0 | 12 | 83.3% | 75.0% |
| crd | absent_null | standard tuned | openai/gpt-oss-20b | 6 | 6 | 0 | 0 | 0 | 12 | 50.0% | 41.7% |
| crd | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 75.0% |
| crd | absent_null | jsonrag default | openai/gpt-oss-20b | 7 | 5 | 0 | 0 | 0 | 12 | 58.3% | 50.0% |
| crd | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 66.7% |
| crd | absent_null | jsonrag tuned | openai/gpt-oss-20b | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 66.7% |
| crd | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 75.0% |
| crd | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 5 | 0 | 0 | 0 | 12 | 58.3% | 50.0% |
| crd | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 75.0% |
| crd | absent_null | jq agent | openai/gpt-oss-20b | 8 | 4 | 0 | 0 | 0 | 12 | 66.7% | 58.3% |
| crd | absent_null | whole document | deepseek/deepseek-v4.1-flash | 9 | 3 | 0 | 0 | 0 | 12 | 75.0% | 66.7% |
| crd | absent_null | whole document | openai/gpt-oss-20b | 7 | 5 | 0 | 0 | 0 | 12 | 58.3% | 58.3% |
| cyclonedx | find_unit | standard default | deepseek/deepseek-v4.1-flash | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard default | openai/gpt-oss-20b | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | standard tuned | openai/gpt-oss-20b | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 62.5% |
| cyclonedx | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag default | openai/gpt-oss-20b | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | openai/gpt-oss-20b | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 7 | 0 | 0 | 0 | 16 | 56.2% | 62.5% |
| cyclonedx | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 16 | 0 | 0 | 0 | 0 | 16 | 100.0% | 100.0% |
| cyclonedx | find_unit | jq agent | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 6.2% |
| cyclonedx | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| cyclonedx | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| cyclonedx | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 5 | 6 | 0 | 0 | 0 | 11 | 45.5% | 45.5% |
| cyclonedx | deep_fact | standard default | openai/gpt-oss-20b | 4 | 7 | 0 | 0 | 0 | 11 | 36.4% | 36.4% |
| cyclonedx | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| cyclonedx | deep_fact | standard tuned | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| cyclonedx | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| cyclonedx | deep_fact | jsonrag default | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| cyclonedx | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| cyclonedx | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| cyclonedx | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| cyclonedx | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| cyclonedx | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jq agent | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 90.9% |
| cyclonedx | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| cyclonedx | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| cyclonedx | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | standard default | openai/gpt-oss-20b | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 0.0% |
| cyclonedx | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | standard tuned | openai/gpt-oss-20b | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | jsonrag default | openai/gpt-oss-20b | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 10 | 0 | 0 | 0 | 10 | 0.0% | 10.0% |
| cyclonedx | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 60.0% |
| cyclonedx | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 8 | 0 | 0 | 0 | 10 | 20.0% | 30.0% |
| cyclonedx | count_list | jq agent | deepseek/deepseek-v4.1-flash | 7 | 3 | 0 | 0 | 0 | 10 | 70.0% | 80.0% |
| cyclonedx | count_list | jq agent | openai/gpt-oss-20b | 3 | 7 | 0 | 0 | 0 | 10 | 30.0% | 30.0% |
| cyclonedx | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| cyclonedx | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| cyclonedx | join | standard default | deepseek/deepseek-v4.1-flash | 4 | 6 | 0 | 0 | 0 | 10 | 40.0% | 40.0% |
| cyclonedx | join | standard default | openai/gpt-oss-20b | 1 | 9 | 0 | 0 | 0 | 10 | 10.0% | 10.0% |
| cyclonedx | join | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 3 | 0 | 0 | 0 | 10 | 70.0% | 70.0% |
| cyclonedx | join | standard tuned | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 70.0% |
| cyclonedx | join | jsonrag default | deepseek/deepseek-v4.1-flash | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 50.0% |
| cyclonedx | join | jsonrag default | openai/gpt-oss-20b | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 50.0% |
| cyclonedx | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 50.0% |
| cyclonedx | join | jsonrag tuned | openai/gpt-oss-20b | 5 | 5 | 0 | 0 | 0 | 10 | 50.0% | 50.0% |
| cyclonedx | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 80.0% |
| cyclonedx | join | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 6 | 0 | 0 | 0 | 10 | 40.0% | 40.0% |
| cyclonedx | join | jq agent | deepseek/deepseek-v4.1-flash | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 90.0% |
| cyclonedx | join | jq agent | openai/gpt-oss-20b | 2 | 8 | 0 | 0 | 0 | 10 | 20.0% | 30.0% |
| cyclonedx | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| cyclonedx | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 10 | 0 | 10 | 0.0% | 0.0% |
| cyclonedx | absent_null | standard default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard default | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| cyclonedx | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 9 | 0 | 9 | 0.0% | 0.0% |
| cyclonedx | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 9 | 0 | 9 | 0.0% | 0.0% |
| fhir | find_unit | standard default | deepseek/deepseek-v4.1-flash | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 56.2% |
| fhir | find_unit | standard default | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 62.5% |
| fhir | find_unit | standard tuned | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 43.8% |
| fhir | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 6.2% |
| fhir | find_unit | jsonrag default | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 31.2% |
| fhir | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 6.2% |
| fhir | find_unit | jsonrag tuned | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 31.2% |
| fhir | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 37.5% |
| fhir | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 37.5% |
| fhir | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 50.0% |
| fhir | find_unit | jq agent | openai/gpt-oss-20b | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 18.8% |
| fhir | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 18.8% |
| fhir | deep_fact | standard default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 18.8% |
| fhir | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 25.0% |
| fhir | deep_fact | standard tuned | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| fhir | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 12 | 0 | 0 | 2 | 16 | 12.5% | 6.2% |
| fhir | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 6.2% |
| fhir | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 12 | 0 | 0 | 2 | 16 | 12.5% | 6.2% |
| fhir | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 6.2% |
| fhir | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 7 | 0 | 0 | 2 | 16 | 43.8% | 37.5% |
| fhir | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 10 | 0 | 0 | 2 | 16 | 25.0% | 18.8% |
| fhir | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| fhir | deep_fact | jq agent | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 12.5% |
| fhir | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 25.0% |
| fhir | count_list | standard default | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 6.2% |
| fhir | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | count_list | standard tuned | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 12.5% |
| fhir | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jsonrag default | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 12.5% |
| fhir | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 12.5% |
| fhir | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 12.5% |
| fhir | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jq agent | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 50.0% |
| fhir | count_list | jq agent | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | join | standard default | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 31.2% |
| fhir | join | standard default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| fhir | join | standard tuned | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 37.5% |
| fhir | join | standard tuned | openai/gpt-oss-20b | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 25.0% |
| fhir | join | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 12 | 0 | 0 | 1 | 16 | 18.8% | 25.0% |
| fhir | join | jsonrag default | openai/gpt-oss-20b | 2 | 13 | 0 | 0 | 1 | 16 | 12.5% | 12.5% |
| fhir | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 12 | 0 | 0 | 1 | 16 | 18.8% | 25.0% |
| fhir | join | jsonrag tuned | openai/gpt-oss-20b | 2 | 13 | 0 | 0 | 1 | 16 | 12.5% | 12.5% |
| fhir | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 6 | 0 | 0 | 1 | 16 | 56.2% | 75.0% |
| fhir | join | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 7 | 0 | 0 | 1 | 16 | 50.0% | 56.2% |
| fhir | join | jq agent | deepseek/deepseek-v4.1-flash | 13 | 3 | 0 | 0 | 0 | 16 | 81.2% | 93.8% |
| fhir | join | jq agent | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 12.5% |
| fhir | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | absent_null | standard default | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| fhir | absent_null | standard default | openai/gpt-oss-20b | 7 | 4 | 0 | 0 | 0 | 11 | 63.6% | 63.6% |
| fhir | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | standard tuned | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| fhir | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag default | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| fhir | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| fhir | absent_null | jq agent | openai/gpt-oss-20b | 8 | 3 | 0 | 0 | 0 | 11 | 72.7% | 81.8% |
| fhir | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| fhir | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| geojson | find_unit | standard default | deepseek/deepseek-v4.1-flash | 2 | 8 | 0 | 0 | 0 | 10 | 20.0% | 20.0% |
| geojson | find_unit | standard default | openai/gpt-oss-20b | 1 | 9 | 0 | 0 | 0 | 10 | 10.0% | 10.0% |
| geojson | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| geojson | find_unit | standard tuned | openai/gpt-oss-20b | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| geojson | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| geojson | find_unit | jsonrag default | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| geojson | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| geojson | find_unit | jsonrag tuned | openai/gpt-oss-20b | 6 | 4 | 0 | 0 | 0 | 10 | 60.0% | 60.0% |
| geojson | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| geojson | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| geojson | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| geojson | find_unit | jq agent | openai/gpt-oss-20b | 8 | 2 | 0 | 0 | 0 | 10 | 80.0% | 90.0% |
| geojson | find_unit | whole document | deepseek/deepseek-v4.1-flash | 9 | 1 | 0 | 0 | 0 | 10 | 90.0% | 90.0% |
| geojson | find_unit | whole document | openai/gpt-oss-20b | 10 | 0 | 0 | 0 | 0 | 10 | 100.0% | 100.0% |
| geojson | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 12 | 4 | 0 | 0 | 0 | 16 | 75.0% | 81.2% |
| geojson | deep_fact | standard default | openai/gpt-oss-20b | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| geojson | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 50.0% |
| geojson | deep_fact | standard tuned | openai/gpt-oss-20b | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 56.2% |
| geojson | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 68.8% |
| geojson | deep_fact | jsonrag default | openai/gpt-oss-20b | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| geojson | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 68.8% |
| geojson | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| geojson | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 12 | 4 | 0 | 0 | 0 | 16 | 75.0% | 87.5% |
| geojson | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 10 | 6 | 0 | 0 | 0 | 16 | 62.5% | 75.0% |
| geojson | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 14 | 2 | 0 | 0 | 0 | 16 | 87.5% | 93.8% |
| geojson | deep_fact | jq agent | openai/gpt-oss-20b | 14 | 2 | 0 | 0 | 0 | 16 | 87.5% | 87.5% |
| geojson | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 15 | 1 | 0 | 0 | 0 | 16 | 93.8% | 100.0% |
| geojson | deep_fact | whole document | openai/gpt-oss-20b | 14 | 2 | 0 | 0 | 0 | 16 | 87.5% | 100.0% |
| geojson | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 33.3% |
| geojson | count_list | standard default | openai/gpt-oss-20b | 1 | 8 | 0 | 0 | 0 | 9 | 11.1% | 11.1% |
| geojson | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 33.3% |
| geojson | count_list | standard tuned | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 33.3% |
| geojson | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 7 | 0 | 0 | 0 | 9 | 22.2% | 22.2% |
| geojson | count_list | jsonrag default | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 33.3% |
| geojson | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 7 | 0 | 0 | 0 | 9 | 22.2% | 22.2% |
| geojson | count_list | jsonrag tuned | openai/gpt-oss-20b | 3 | 6 | 0 | 0 | 0 | 9 | 33.3% | 33.3% |
| geojson | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 77.8% |
| geojson | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 5 | 0 | 0 | 0 | 9 | 44.4% | 44.4% |
| geojson | count_list | jq agent | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | count_list | jq agent | openai/gpt-oss-20b | 7 | 2 | 0 | 0 | 0 | 9 | 77.8% | 77.8% |
| geojson | count_list | whole document | deepseek/deepseek-v4.1-flash | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| geojson | count_list | whole document | openai/gpt-oss-20b | 2 | 7 | 0 | 0 | 0 | 9 | 22.2% | 22.2% |
| geojson | join | standard default | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | join | standard default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | join | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | join | standard tuned | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | join | jsonrag default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | join | jsonrag default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| geojson | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | join | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| geojson | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | join | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | join | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | jq agent | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | standard default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | standard default | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 88.9% |
| geojson | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | standard tuned | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |
| geojson | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag default | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | openai/gpt-oss-20b | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 100.0% |
| geojson | absent_null | whole document | deepseek/deepseek-v4.1-flash | 9 | 0 | 0 | 0 | 0 | 9 | 100.0% | 88.9% |
| geojson | absent_null | whole document | openai/gpt-oss-20b | 8 | 1 | 0 | 0 | 0 | 9 | 88.9% | 88.9% |

#### On run 0's drawn questions (198 questions)

| format | kind | column | model | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| openapi-small | find_unit | standard default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| openapi-small | find_unit | standard default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | find_unit | standard tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 37.5% |
| openapi-small | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | find_unit | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| openapi-small | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | find_unit | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 37.5% |
| openapi-small | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| openapi-small | find_unit | jq agent | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| openapi-small | find_unit | whole document | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | find_unit | whole document | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-small | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | deep_fact | standard default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | deep_fact | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | deep_fact | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | deep_fact | jq agent | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 50.0% |
| openapi-small | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | deep_fact | whole document | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | count_list | standard default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 37.5% |
| openapi-small | count_list | standard default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| openapi-small | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-small | count_list | standard tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-small | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | count_list | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| openapi-small | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | count_list | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-small | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| openapi-small | count_list | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | count_list | jq agent | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-small | count_list | whole document | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-small | count_list | whole document | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | join | standard default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | standard default | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 75.0% |
| openapi-small | join | standard tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | join | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-small | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-small | join | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | jq agent | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 50.0% |
| openapi-small | join | whole document | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| openapi-small | join | whole document | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 62.5% |
| openapi-small | absent_null | standard default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | absent_null | standard default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | standard tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| openapi-small | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| openapi-small | absent_null | jq agent | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | whole document | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | absent_null | whole document | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-large | find_unit | standard default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 37.5% |
| openapi-large | find_unit | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 37.5% |
| openapi-large | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 37.5% |
| openapi-large | find_unit | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-large | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 50.0% |
| openapi-large | find_unit | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-large | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 50.0% |
| openapi-large | find_unit | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 75.0% |
| openapi-large | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 62.5% |
| openapi-large | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-large | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 62.5% |
| openapi-large | find_unit | jq agent | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 75.0% |
| openapi-large | deep_fact | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 75.0% |
| openapi-large | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 50.0% |
| openapi-large | deep_fact | standard tuned | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 87.5% |
| openapi-large | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-large | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-large | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 75.0% |
| openapi-large | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 62.5% |
| openapi-large | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 100.0% |
| openapi-large | deep_fact | jq agent | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 87.5% |
| openapi-large | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | standard tuned | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| openapi-large | count_list | jsonrag default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| openapi-large | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| openapi-large | count_list | jsonrag tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| openapi-large | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-large | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| openapi-large | count_list | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-large | count_list | jq agent | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| openapi-large | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | join | standard default | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-large | join | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| openapi-large | join | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-large | join | standard tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | join | jsonrag default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| openapi-large | join | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-large | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| openapi-large | join | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| openapi-large | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 87.5% |
| openapi-large | join | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | join | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| openapi-large | join | jq agent | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| openapi-large | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | absent_null | standard default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-large | absent_null | standard default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-large | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-large | absent_null | standard tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| openapi-large | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-large | absent_null | jsonrag default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-large | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-large | absent_null | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-large | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-large | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-large | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| openapi-large | absent_null | jq agent | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| openapi-large | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| crd | find_unit | standard default | deepseek/deepseek-v4.1-flash | 3 | 3 | 0 | 0 | 0 | 6 | 50.0% | 50.0% |
| crd | find_unit | standard default | openai/gpt-oss-20b | 2 | 4 | 0 | 0 | 0 | 6 | 33.3% | 33.3% |
| crd | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 3 | 0 | 0 | 0 | 6 | 50.0% | 50.0% |
| crd | find_unit | standard tuned | openai/gpt-oss-20b | 3 | 3 | 0 | 0 | 0 | 6 | 50.0% | 50.0% |
| crd | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jsonrag default | openai/gpt-oss-20b | 4 | 2 | 0 | 0 | 0 | 6 | 66.7% | 66.7% |
| crd | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned | openai/gpt-oss-20b | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | jq agent | openai/gpt-oss-20b | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | whole document | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| crd | find_unit | whole document | openai/gpt-oss-20b | 2 | 4 | 0 | 0 | 0 | 6 | 33.3% | 33.3% |
| crd | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | standard default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| crd | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| crd | deep_fact | jq agent | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| crd | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | deep_fact | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | count_list | standard default | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 25.0% |
| crd | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| crd | count_list | standard tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | jsonrag default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | jsonrag tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 25.0% |
| crd | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | jq agent | deepseek/deepseek-v4.1-flash | 1 | 6 | 0 | 0 | 1 | 8 | 12.5% | 25.0% |
| crd | count_list | jq agent | openai/gpt-oss-20b | 0 | 7 | 0 | 0 | 1 | 8 | 0.0% | 12.5% |
| crd | count_list | whole document | deepseek/deepseek-v4.1-flash | 1 | 6 | 0 | 1 | 0 | 8 | 12.5% | 12.5% |
| crd | count_list | whole document | openai/gpt-oss-20b | 0 | 7 | 0 | 1 | 0 | 8 | 0.0% | 0.0% |
| crd | join | standard default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | standard default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| crd | join | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | standard tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | jsonrag default | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| crd | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | jsonrag tuned | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| crd | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | jsonrag tuned with tools | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| crd | join | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | jq agent | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| crd | join | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | join | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| crd | absent_null | standard default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| crd | absent_null | standard default | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 12.5% |
| crd | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 75.0% |
| crd | absent_null | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 25.0% |
| crd | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| crd | absent_null | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 25.0% |
| crd | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| crd | absent_null | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| crd | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| crd | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 37.5% |
| crd | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| crd | absent_null | jq agent | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| crd | absent_null | whole document | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| crd | absent_null | whole document | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| cyclonedx | find_unit | standard default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | standard tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| cyclonedx | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| cyclonedx | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jq agent | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| cyclonedx | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | deep_fact | standard default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | standard tuned | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| cyclonedx | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| cyclonedx | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| cyclonedx | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jq agent | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| cyclonedx | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | standard tuned | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | jsonrag default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| cyclonedx | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| cyclonedx | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 37.5% |
| cyclonedx | count_list | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| cyclonedx | count_list | jq agent | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| cyclonedx | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | join | standard default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| cyclonedx | join | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| cyclonedx | join | standard tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| cyclonedx | join | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | jsonrag default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| cyclonedx | join | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| cyclonedx | join | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| cyclonedx | join | jq agent | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| cyclonedx | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | absent_null | standard default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| geojson | find_unit | standard default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | find_unit | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| geojson | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | find_unit | standard tuned | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | find_unit | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | find_unit | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | find_unit | jq agent | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| geojson | find_unit | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | find_unit | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | deep_fact | standard default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | deep_fact | standard tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| geojson | deep_fact | jsonrag default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| geojson | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | deep_fact | jq agent | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | deep_fact | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | count_list | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 12.5% |
| geojson | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | count_list | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | count_list | jsonrag default | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | count_list | jsonrag tuned | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | count_list | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | count_list | jq agent | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | count_list | whole document | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | count_list | whole document | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | join | standard default | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | join | standard default | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | join | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| geojson | join | standard tuned | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| geojson | join | jsonrag default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | join | jsonrag default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| geojson | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | join | jsonrag tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| geojson | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | join | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| geojson | join | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | jq agent | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | join | whole document | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | standard default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | standard default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 87.5% |
| geojson | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | standard tuned | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| geojson | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | absent_null | whole document | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 87.5% |
| geojson | absent_null | whole document | openai/gpt-oss-20b | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |

#### On questions run 0 never drew (167 questions)

| format | kind | column | model | right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|---|---|---|---|
| openapi-small | find_unit | standard default | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| openapi-small | find_unit | standard default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| openapi-small | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 75.0% |
| openapi-small | find_unit | standard tuned | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| openapi-small | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 75.0% |
| openapi-small | find_unit | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-small | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | find_unit | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 87.5% |
| openapi-small | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| openapi-small | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | find_unit | jq agent | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 50.0% |
| openapi-small | find_unit | whole document | deepseek/deepseek-v4.1-flash | 7 | 0 | 0 | 1 | 0 | 8 | 87.5% | 87.5% |
| openapi-small | find_unit | whole document | openai/gpt-oss-20b | 5 | 2 | 0 | 1 | 0 | 8 | 62.5% | 62.5% |
| openapi-small | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 62.5% |
| openapi-small | deep_fact | standard default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-small | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 87.5% |
| openapi-small | deep_fact | standard tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-small | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 100.0% |
| openapi-small | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 100.0% |
| openapi-small | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 100.0% |
| openapi-small | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 100.0% |
| openapi-small | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-small | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 87.5% |
| openapi-small | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 87.5% |
| openapi-small | deep_fact | jq agent | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 50.0% |
| openapi-small | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 2 | 4 | 0 | 2 | 0 | 8 | 25.0% | 75.0% |
| openapi-small | deep_fact | whole document | openai/gpt-oss-20b | 0 | 6 | 0 | 2 | 0 | 8 | 0.0% | 50.0% |
| openapi-small | count_list | standard default | deepseek/deepseek-v4.1-flash | 1 | 3 | 0 | 0 | 0 | 4 | 25.0% | 25.0% |
| openapi-small | count_list | standard default | openai/gpt-oss-20b | 0 | 4 | 0 | 0 | 0 | 4 | 0.0% | 0.0% |
| openapi-small | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| openapi-small | count_list | standard tuned | openai/gpt-oss-20b | 0 | 4 | 0 | 0 | 0 | 4 | 0.0% | 0.0% |
| openapi-small | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| openapi-small | count_list | jsonrag default | openai/gpt-oss-20b | 1 | 3 | 0 | 0 | 0 | 4 | 25.0% | 25.0% |
| openapi-small | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| openapi-small | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 4 | 0 | 0 | 0 | 4 | 0.0% | 0.0% |
| openapi-small | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| openapi-small | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 3 | 0 | 0 | 0 | 4 | 25.0% | 50.0% |
| openapi-small | count_list | jq agent | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| openapi-small | count_list | jq agent | openai/gpt-oss-20b | 1 | 3 | 0 | 0 | 0 | 4 | 25.0% | 50.0% |
| openapi-small | count_list | whole document | deepseek/deepseek-v4.1-flash | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| openapi-small | count_list | whole document | openai/gpt-oss-20b | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| openapi-small | join | standard default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | standard default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | standard tuned | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| openapi-small | join | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | jsonrag default | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| openapi-small | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | jsonrag tuned | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| openapi-small | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | jq agent | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| openapi-small | join | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | join | whole document | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| openapi-small | absent_null | standard default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | standard default | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | standard tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag default | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | jq agent | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | whole document | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-small | absent_null | whole document | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | find_unit | standard default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| openapi-large | find_unit | standard default | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 50.0% |
| openapi-large | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 37.5% |
| openapi-large | find_unit | standard tuned | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| openapi-large | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| openapi-large | find_unit | jsonrag default | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-large | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| openapi-large | find_unit | jsonrag tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-large | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 62.5% |
| openapi-large | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 62.5% |
| openapi-large | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| openapi-large | find_unit | jq agent | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 12.5% |
| openapi-large | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | deep_fact | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 50.0% |
| openapi-large | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | deep_fact | standard tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 62.5% |
| openapi-large | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 87.5% |
| openapi-large | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 75.0% |
| openapi-large | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 100.0% |
| openapi-large | deep_fact | jq agent | openai/gpt-oss-20b | 1 | 7 | 0 | 0 | 0 | 8 | 12.5% | 25.0% |
| openapi-large | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 6 | 0 | 0 | 0 | 6 | 0.0% | 0.0% |
| openapi-large | count_list | standard default | openai/gpt-oss-20b | 1 | 5 | 0 | 0 | 0 | 6 | 16.7% | 16.7% |
| openapi-large | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 6 | 0 | 0 | 0 | 6 | 0.0% | 0.0% |
| openapi-large | count_list | standard tuned | openai/gpt-oss-20b | 0 | 6 | 0 | 0 | 0 | 6 | 0.0% | 0.0% |
| openapi-large | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 4 | 0 | 0 | 0 | 6 | 33.3% | 33.3% |
| openapi-large | count_list | jsonrag default | openai/gpt-oss-20b | 1 | 5 | 0 | 0 | 0 | 6 | 16.7% | 16.7% |
| openapi-large | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 4 | 0 | 0 | 0 | 6 | 33.3% | 33.3% |
| openapi-large | count_list | jsonrag tuned | openai/gpt-oss-20b | 1 | 5 | 0 | 0 | 0 | 6 | 16.7% | 16.7% |
| openapi-large | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 5 | 1 | 0 | 0 | 0 | 6 | 83.3% | 83.3% |
| openapi-large | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 5 | 1 | 0 | 0 | 0 | 6 | 83.3% | 83.3% |
| openapi-large | count_list | jq agent | deepseek/deepseek-v4.1-flash | 6 | 0 | 0 | 0 | 0 | 6 | 100.0% | 100.0% |
| openapi-large | count_list | jq agent | openai/gpt-oss-20b | 1 | 5 | 0 | 0 | 0 | 6 | 16.7% | 16.7% |
| openapi-large | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 6 | 0 | 6 | 0.0% | 0.0% |
| openapi-large | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 6 | 0 | 6 | 0.0% | 0.0% |
| openapi-large | join | standard default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | standard default | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | standard tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | join | jsonrag default | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | join | jsonrag tuned | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | join | jq agent | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | join | jq agent | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| openapi-large | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| openapi-large | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| openapi-large | absent_null | standard default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | standard default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| openapi-large | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | standard tuned | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | jsonrag default | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | jsonrag tuned | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| openapi-large | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | jq agent | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| openapi-large | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| openapi-large | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| crd | find_unit | standard default | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| crd | find_unit | standard default | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| crd | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| crd | find_unit | standard tuned | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| crd | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | find_unit | whole document | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | standard default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | standard tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | deep_fact | whole document | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | count_list | standard default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | standard default | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | standard tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| crd | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | jsonrag default | openai/gpt-oss-20b | 2 | 6 | 0 | 0 | 0 | 8 | 25.0% | 25.0% |
| crd | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| crd | count_list | jsonrag tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| crd | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 87.5% |
| crd | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| crd | count_list | jq agent | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 50.0% |
| crd | count_list | jq agent | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| crd | count_list | whole document | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| crd | count_list | whole document | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 37.5% |
| crd | join | standard default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | standard default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | standard tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| crd | join | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | join | whole document | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| crd | absent_null | standard default | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | standard default | openai/gpt-oss-20b | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| crd | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | standard tuned | openai/gpt-oss-20b | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jsonrag default | openai/gpt-oss-20b | 4 | 0 | 0 | 0 | 0 | 4 | 100.0% | 100.0% |
| crd | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jsonrag tuned | openai/gpt-oss-20b | 4 | 0 | 0 | 0 | 0 | 4 | 100.0% | 100.0% |
| crd | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | jq agent | openai/gpt-oss-20b | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | whole document | deepseek/deepseek-v4.1-flash | 3 | 1 | 0 | 0 | 0 | 4 | 75.0% | 75.0% |
| crd | absent_null | whole document | openai/gpt-oss-20b | 2 | 2 | 0 | 0 | 0 | 4 | 50.0% | 50.0% |
| cyclonedx | find_unit | standard default | deepseek/deepseek-v4.1-flash | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard default | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | standard tuned | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 50.0% |
| cyclonedx | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag default | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| cyclonedx | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| cyclonedx | find_unit | jq agent | openai/gpt-oss-20b | 0 | 8 | 0 | 0 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 8 | 0 | 8 | 0.0% | 0.0% |
| cyclonedx | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 2 | 1 | 0 | 0 | 0 | 3 | 66.7% | 66.7% |
| cyclonedx | deep_fact | standard default | openai/gpt-oss-20b | 1 | 2 | 0 | 0 | 0 | 3 | 33.3% | 33.3% |
| cyclonedx | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 1 | 0 | 0 | 0 | 3 | 66.7% | 66.7% |
| cyclonedx | deep_fact | standard tuned | openai/gpt-oss-20b | 2 | 1 | 0 | 0 | 0 | 3 | 66.7% | 66.7% |
| cyclonedx | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jsonrag default | openai/gpt-oss-20b | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 3 | 0 | 0 | 0 | 0 | 3 | 100.0% | 100.0% |
| cyclonedx | deep_fact | jq agent | openai/gpt-oss-20b | 2 | 1 | 0 | 0 | 0 | 3 | 66.7% | 100.0% |
| cyclonedx | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 3 | 0 | 3 | 0.0% | 0.0% |
| cyclonedx | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 3 | 0 | 3 | 0.0% | 0.0% |
| cyclonedx | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | standard default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | standard tuned | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | jq agent | deepseek/deepseek-v4.1-flash | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| cyclonedx | count_list | jq agent | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| cyclonedx | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | join | standard default | deepseek/deepseek-v4.1-flash | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| cyclonedx | join | standard default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | join | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | standard tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag default | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| cyclonedx | join | jq agent | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| cyclonedx | join | jq agent | openai/gpt-oss-20b | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 100.0% |
| cyclonedx | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 2 | 0 | 2 | 0.0% | 0.0% |
| cyclonedx | absent_null | standard default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | standard tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| cyclonedx | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 1 | 0 | 1 | 0.0% | 0.0% |
| cyclonedx | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 1 | 0 | 1 | 0.0% | 0.0% |
| fhir | find_unit | standard default | deepseek/deepseek-v4.1-flash | 7 | 9 | 0 | 0 | 0 | 16 | 43.8% | 56.2% |
| fhir | find_unit | standard default | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 62.5% |
| fhir | find_unit | standard tuned | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 43.8% |
| fhir | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 6.2% |
| fhir | find_unit | jsonrag default | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 31.2% |
| fhir | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 6.2% |
| fhir | find_unit | jsonrag tuned | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 31.2% |
| fhir | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 37.5% |
| fhir | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 15 | 0 | 0 | 1 | 16 | 0.0% | 37.5% |
| fhir | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 50.0% |
| fhir | find_unit | jq agent | openai/gpt-oss-20b | 0 | 16 | 0 | 0 | 0 | 16 | 0.0% | 18.8% |
| fhir | find_unit | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | find_unit | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 18.8% |
| fhir | deep_fact | standard default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 18.8% |
| fhir | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 25.0% |
| fhir | deep_fact | standard tuned | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| fhir | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 2 | 12 | 0 | 0 | 2 | 16 | 12.5% | 6.2% |
| fhir | deep_fact | jsonrag default | openai/gpt-oss-20b | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 6.2% |
| fhir | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 2 | 12 | 0 | 0 | 2 | 16 | 12.5% | 6.2% |
| fhir | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 6.2% |
| fhir | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 7 | 7 | 0 | 0 | 2 | 16 | 43.8% | 37.5% |
| fhir | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 10 | 0 | 0 | 2 | 16 | 25.0% | 18.8% |
| fhir | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 11 | 5 | 0 | 0 | 0 | 16 | 68.8% | 68.8% |
| fhir | deep_fact | jq agent | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 12.5% |
| fhir | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | deep_fact | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | count_list | standard default | deepseek/deepseek-v4.1-flash | 3 | 13 | 0 | 0 | 0 | 16 | 18.8% | 25.0% |
| fhir | count_list | standard default | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 6.2% |
| fhir | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | count_list | standard tuned | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 12.5% |
| fhir | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jsonrag default | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 12.5% |
| fhir | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jsonrag tuned | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 12.5% |
| fhir | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 13 | 0 | 0 | 2 | 16 | 6.2% | 12.5% |
| fhir | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 0 | 14 | 0 | 0 | 2 | 16 | 0.0% | 0.0% |
| fhir | count_list | jq agent | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 50.0% |
| fhir | count_list | jq agent | openai/gpt-oss-20b | 1 | 15 | 0 | 0 | 0 | 16 | 6.2% | 25.0% |
| fhir | count_list | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | count_list | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | join | standard default | deepseek/deepseek-v4.1-flash | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 31.2% |
| fhir | join | standard default | openai/gpt-oss-20b | 4 | 12 | 0 | 0 | 0 | 16 | 25.0% | 25.0% |
| fhir | join | standard tuned | deepseek/deepseek-v4.1-flash | 6 | 10 | 0 | 0 | 0 | 16 | 37.5% | 37.5% |
| fhir | join | standard tuned | openai/gpt-oss-20b | 5 | 11 | 0 | 0 | 0 | 16 | 31.2% | 25.0% |
| fhir | join | jsonrag default | deepseek/deepseek-v4.1-flash | 3 | 12 | 0 | 0 | 1 | 16 | 18.8% | 25.0% |
| fhir | join | jsonrag default | openai/gpt-oss-20b | 2 | 13 | 0 | 0 | 1 | 16 | 12.5% | 12.5% |
| fhir | join | jsonrag tuned | deepseek/deepseek-v4.1-flash | 3 | 12 | 0 | 0 | 1 | 16 | 18.8% | 25.0% |
| fhir | join | jsonrag tuned | openai/gpt-oss-20b | 2 | 13 | 0 | 0 | 1 | 16 | 12.5% | 12.5% |
| fhir | join | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 6 | 0 | 0 | 1 | 16 | 56.2% | 75.0% |
| fhir | join | jsonrag tuned with tools | openai/gpt-oss-20b | 8 | 7 | 0 | 0 | 1 | 16 | 50.0% | 56.2% |
| fhir | join | jq agent | deepseek/deepseek-v4.1-flash | 13 | 3 | 0 | 0 | 0 | 16 | 81.2% | 93.8% |
| fhir | join | jq agent | openai/gpt-oss-20b | 2 | 14 | 0 | 0 | 0 | 16 | 12.5% | 12.5% |
| fhir | join | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | join | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 16 | 0 | 16 | 0.0% | 0.0% |
| fhir | absent_null | standard default | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| fhir | absent_null | standard default | openai/gpt-oss-20b | 7 | 4 | 0 | 0 | 0 | 11 | 63.6% | 63.6% |
| fhir | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | standard tuned | openai/gpt-oss-20b | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| fhir | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag default | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 9 | 2 | 0 | 0 | 0 | 11 | 81.8% | 81.8% |
| fhir | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 11 | 0 | 0 | 0 | 0 | 11 | 100.0% | 100.0% |
| fhir | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 10 | 1 | 0 | 0 | 0 | 11 | 90.9% | 90.9% |
| fhir | absent_null | jq agent | openai/gpt-oss-20b | 8 | 3 | 0 | 0 | 0 | 11 | 72.7% | 81.8% |
| fhir | absent_null | whole document | deepseek/deepseek-v4.1-flash | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| fhir | absent_null | whole document | openai/gpt-oss-20b | 0 | 0 | 0 | 11 | 0 | 11 | 0.0% | 0.0% |
| geojson | find_unit | standard default | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | standard default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | standard tuned | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | standard tuned | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | jsonrag default | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | jsonrag tuned | openai/gpt-oss-20b | 0 | 2 | 0 | 0 | 0 | 2 | 0.0% | 0.0% |
| geojson | find_unit | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | jsonrag tuned with tools | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | jq agent | deepseek/deepseek-v4.1-flash | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | jq agent | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | find_unit | whole document | deepseek/deepseek-v4.1-flash | 1 | 1 | 0 | 0 | 0 | 2 | 50.0% | 50.0% |
| geojson | find_unit | whole document | openai/gpt-oss-20b | 2 | 0 | 0 | 0 | 0 | 2 | 100.0% | 100.0% |
| geojson | deep_fact | standard default | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 75.0% |
| geojson | deep_fact | standard default | openai/gpt-oss-20b | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |
| geojson | deep_fact | standard tuned | deepseek/deepseek-v4.1-flash | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 50.0% |
| geojson | deep_fact | standard tuned | openai/gpt-oss-20b | 3 | 5 | 0 | 0 | 0 | 8 | 37.5% | 62.5% |
| geojson | deep_fact | jsonrag default | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 75.0% |
| geojson | deep_fact | jsonrag default | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | deep_fact | jsonrag tuned | deepseek/deepseek-v4.1-flash | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 75.0% |
| geojson | deep_fact | jsonrag tuned | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 75.0% |
| geojson | deep_fact | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 87.5% |
| geojson | deep_fact | jsonrag tuned with tools | openai/gpt-oss-20b | 4 | 4 | 0 | 0 | 0 | 8 | 50.0% | 75.0% |
| geojson | deep_fact | jq agent | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| geojson | deep_fact | jq agent | openai/gpt-oss-20b | 8 | 0 | 0 | 0 | 0 | 8 | 100.0% | 100.0% |
| geojson | deep_fact | whole document | deepseek/deepseek-v4.1-flash | 7 | 1 | 0 | 0 | 0 | 8 | 87.5% | 100.0% |
| geojson | deep_fact | whole document | openai/gpt-oss-20b | 6 | 2 | 0 | 0 | 0 | 8 | 75.0% | 100.0% |
| geojson | count_list | standard default | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | standard default | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | standard tuned | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | standard tuned | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | jsonrag default | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | jsonrag tuned | deepseek/deepseek-v4.1-flash | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | count_list | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | count_list | whole document | openai/gpt-oss-20b | 0 | 1 | 0 | 0 | 0 | 1 | 0.0% | 0.0% |
| geojson | absent_null | standard default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | standard default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | standard tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | standard tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag default | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag default | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jsonrag tuned with tools | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | jq agent | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | whole document | deepseek/deepseek-v4.1-flash | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |
| geojson | absent_null | whole document | openai/gpt-oss-20b | 1 | 0 | 0 | 0 | 0 | 1 | 100.0% | 100.0% |

### Refused builds (refused build, counted wrong for every jsonrag column)

#### On all questions (365 questions)

| format | column | questions | reason |
|---|---|---|---|
| fhir | jsonrag default | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |
| fhir | jsonrag tuned | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |
| fhir | jsonrag tuned with tools | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |

#### On run 0's drawn questions (198 questions)

| format | column | questions | reason |
|---|---|---|---|

#### On questions run 0 never drew (167 questions)

| format | column | questions | reason |
|---|---|---|---|
| fhir | jsonrag default | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |
| fhir | jsonrag tuned | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |
| fhir | jsonrag tuned with tools | 12 | CapError: eval/corpus/data/fhir/3bbb6aec-41a3-5825-b6cf-422832002f96.json: exceeds the units cap of 13,524; the document has 13,640 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units; CapError: eval/corpus/data/fhir/f5efdf3f-5b53-5c9f-95a6-047275107c46.json: exceeds the units cap of 13,524; the document has 14,140 units, and every primary unit is embedded unless the ranking is "lexical"; raise the cap with max_units |

## Rank of the first gold piece

### Tuning set

#### On all questions

| format | column | ranking | questions | recall@5 | recall@10 | every field |
|---|---|---|---|---|---|---|
| crd | standard default | embedding | 106 | 67.0% | 75.5% | 88.7% |
| crd | standard tuned | embedding | 106 | 89.6% | 94.3% | 94.3% |
| crd | standard tuned | hybrid | 106 | 93.4% | 95.3% | 95.3% |
| crd | standard tuned | keyword | 106 | 97.2% | 99.1% | 97.2% |
| crd | jsonrag default | dense | 106 | 66.0% | 69.8% | 84.0% |
| crd | jsonrag default | hybrid 0.5 | 106 | 72.6% | 77.4% | 94.3% |
| crd | jsonrag default | hybrid 0.75 | 106 | 70.8% | 71.7% | 85.8% |
| crd | jsonrag default | lexical | 106 | 78.3% | 83.0% | 95.3% |
| crd | jsonrag tuned | dense | 106 | 66.0% | 69.8% | 84.0% |
| crd | jsonrag tuned | hybrid 0.5 | 106 | 72.6% | 77.4% | 94.3% |
| crd | jsonrag tuned | hybrid 0.75 | 106 | 70.8% | 71.7% | 85.8% |
| crd | jsonrag tuned | lexical | 106 | 78.3% | 83.0% | 95.3% |
| cyclonedx | standard default | embedding | 118 | 64.4% | 68.6% | 56.8% |
| cyclonedx | standard tuned | embedding | 118 | 94.9% | 94.9% | 81.4% |
| cyclonedx | standard tuned | hybrid | 118 | 94.9% | 94.9% | 82.2% |
| cyclonedx | standard tuned | keyword | 118 | 90.7% | 93.2% | 82.2% |
| cyclonedx | jsonrag default | dense | 118 | 94.1% | 94.9% | 83.1% |
| cyclonedx | jsonrag default | hybrid 0.5 | 118 | 94.1% | 96.6% | 83.9% |
| cyclonedx | jsonrag default | hybrid 0.75 | 118 | 96.6% | 96.6% | 84.7% |
| cyclonedx | jsonrag default | lexical | 118 | 87.3% | 91.5% | 81.4% |
| cyclonedx | jsonrag tuned | dense | 118 | 94.1% | 94.9% | 83.1% |
| cyclonedx | jsonrag tuned | hybrid 0.5 | 118 | 94.1% | 96.6% | 83.9% |
| cyclonedx | jsonrag tuned | hybrid 0.75 | 118 | 96.6% | 96.6% | 84.7% |
| cyclonedx | jsonrag tuned | lexical | 118 | 87.3% | 91.5% | 81.4% |
| openapi-large | standard default | embedding | 317 | 47.3% | 55.5% | 59.9% |
| openapi-large | standard tuned | embedding | 317 | 55.8% | 61.8% | 65.0% |
| openapi-large | standard tuned | hybrid | 317 | 58.0% | 62.5% | 66.2% |
| openapi-large | standard tuned | keyword | 317 | 41.6% | 49.2% | 54.9% |
| openapi-large | jsonrag default | dense | 317 | 63.4% | 70.3% | 66.2% |
| openapi-large | jsonrag default | hybrid 0.5 | 317 | 61.2% | 65.3% | 65.3% |
| openapi-large | jsonrag default | hybrid 0.75 | 317 | 64.4% | 70.3% | 66.2% |
| openapi-large | jsonrag default | lexical | 317 | 53.0% | 57.4% | 54.6% |
| openapi-large | jsonrag tuned | dense | 317 | 63.4% | 70.3% | 66.2% |
| openapi-large | jsonrag tuned | hybrid 0.5 | 317 | 61.2% | 65.3% | 65.3% |
| openapi-large | jsonrag tuned | hybrid 0.75 | 317 | 64.4% | 70.3% | 66.2% |
| openapi-large | jsonrag tuned | lexical | 317 | 53.0% | 57.4% | 54.6% |
| openapi-small | standard default | embedding | 1171 | 62.1% | 83.0% | 95.4% |
| openapi-small | standard tuned | embedding | 1171 | 69.0% | 87.4% | 95.6% |
| openapi-small | standard tuned | hybrid | 1171 | 70.6% | 88.1% | 96.2% |
| openapi-small | standard tuned | keyword | 1171 | 68.6% | 83.1% | 91.5% |
| openapi-small | jsonrag default | dense | 797 | 83.3% | 90.3% | 95.0% |
| openapi-small | jsonrag default | hybrid 0.5 | 797 | 84.7% | 91.2% | 93.7% |
| openapi-small | jsonrag default | hybrid 0.75 | 797 | 84.2% | 90.8% | 94.5% |
| openapi-small | jsonrag default | lexical | 797 | 78.8% | 85.3% | 89.2% |
| openapi-small | jsonrag tuned | dense | 797 | 83.3% | 90.3% | 95.0% |
| openapi-small | jsonrag tuned | hybrid 0.5 | 797 | 84.7% | 91.2% | 93.7% |
| openapi-small | jsonrag tuned | hybrid 0.75 | 797 | 84.2% | 90.8% | 94.5% |
| openapi-small | jsonrag tuned | lexical | 797 | 78.8% | 85.3% | 89.2% |

#### On run 0's drawn questions

No rows.

#### On questions run 0 never drew

| format | column | ranking | questions | recall@5 | recall@10 | every field |
|---|---|---|---|---|---|---|
| crd | standard default | embedding | 106 | 67.0% | 75.5% | 88.7% |
| crd | standard tuned | embedding | 106 | 89.6% | 94.3% | 94.3% |
| crd | standard tuned | hybrid | 106 | 93.4% | 95.3% | 95.3% |
| crd | standard tuned | keyword | 106 | 97.2% | 99.1% | 97.2% |
| crd | jsonrag default | dense | 106 | 66.0% | 69.8% | 84.0% |
| crd | jsonrag default | hybrid 0.5 | 106 | 72.6% | 77.4% | 94.3% |
| crd | jsonrag default | hybrid 0.75 | 106 | 70.8% | 71.7% | 85.8% |
| crd | jsonrag default | lexical | 106 | 78.3% | 83.0% | 95.3% |
| crd | jsonrag tuned | dense | 106 | 66.0% | 69.8% | 84.0% |
| crd | jsonrag tuned | hybrid 0.5 | 106 | 72.6% | 77.4% | 94.3% |
| crd | jsonrag tuned | hybrid 0.75 | 106 | 70.8% | 71.7% | 85.8% |
| crd | jsonrag tuned | lexical | 106 | 78.3% | 83.0% | 95.3% |
| cyclonedx | standard default | embedding | 118 | 64.4% | 68.6% | 56.8% |
| cyclonedx | standard tuned | embedding | 118 | 94.9% | 94.9% | 81.4% |
| cyclonedx | standard tuned | hybrid | 118 | 94.9% | 94.9% | 82.2% |
| cyclonedx | standard tuned | keyword | 118 | 90.7% | 93.2% | 82.2% |
| cyclonedx | jsonrag default | dense | 118 | 94.1% | 94.9% | 83.1% |
| cyclonedx | jsonrag default | hybrid 0.5 | 118 | 94.1% | 96.6% | 83.9% |
| cyclonedx | jsonrag default | hybrid 0.75 | 118 | 96.6% | 96.6% | 84.7% |
| cyclonedx | jsonrag default | lexical | 118 | 87.3% | 91.5% | 81.4% |
| cyclonedx | jsonrag tuned | dense | 118 | 94.1% | 94.9% | 83.1% |
| cyclonedx | jsonrag tuned | hybrid 0.5 | 118 | 94.1% | 96.6% | 83.9% |
| cyclonedx | jsonrag tuned | hybrid 0.75 | 118 | 96.6% | 96.6% | 84.7% |
| cyclonedx | jsonrag tuned | lexical | 118 | 87.3% | 91.5% | 81.4% |
| openapi-large | standard default | embedding | 317 | 47.3% | 55.5% | 59.9% |
| openapi-large | standard tuned | embedding | 317 | 55.8% | 61.8% | 65.0% |
| openapi-large | standard tuned | hybrid | 317 | 58.0% | 62.5% | 66.2% |
| openapi-large | standard tuned | keyword | 317 | 41.6% | 49.2% | 54.9% |
| openapi-large | jsonrag default | dense | 317 | 63.4% | 70.3% | 66.2% |
| openapi-large | jsonrag default | hybrid 0.5 | 317 | 61.2% | 65.3% | 65.3% |
| openapi-large | jsonrag default | hybrid 0.75 | 317 | 64.4% | 70.3% | 66.2% |
| openapi-large | jsonrag default | lexical | 317 | 53.0% | 57.4% | 54.6% |
| openapi-large | jsonrag tuned | dense | 317 | 63.4% | 70.3% | 66.2% |
| openapi-large | jsonrag tuned | hybrid 0.5 | 317 | 61.2% | 65.3% | 65.3% |
| openapi-large | jsonrag tuned | hybrid 0.75 | 317 | 64.4% | 70.3% | 66.2% |
| openapi-large | jsonrag tuned | lexical | 317 | 53.0% | 57.4% | 54.6% |
| openapi-small | standard default | embedding | 1171 | 62.1% | 83.0% | 95.4% |
| openapi-small | standard tuned | embedding | 1171 | 69.0% | 87.4% | 95.6% |
| openapi-small | standard tuned | hybrid | 1171 | 70.6% | 88.1% | 96.2% |
| openapi-small | standard tuned | keyword | 1171 | 68.6% | 83.1% | 91.5% |
| openapi-small | jsonrag default | dense | 797 | 83.3% | 90.3% | 95.0% |
| openapi-small | jsonrag default | hybrid 0.5 | 797 | 84.7% | 91.2% | 93.7% |
| openapi-small | jsonrag default | hybrid 0.75 | 797 | 84.2% | 90.8% | 94.5% |
| openapi-small | jsonrag default | lexical | 797 | 78.8% | 85.3% | 89.2% |
| openapi-small | jsonrag tuned | dense | 797 | 83.3% | 90.3% | 95.0% |
| openapi-small | jsonrag tuned | hybrid 0.5 | 797 | 84.7% | 91.2% | 93.7% |
| openapi-small | jsonrag tuned | hybrid 0.75 | 797 | 84.2% | 90.8% | 94.5% |
| openapi-small | jsonrag tuned | lexical | 797 | 78.8% | 85.3% | 89.2% |

### Held-out set

#### On all questions

| format | column | ranking | questions | recall@5 | recall@10 | every field |
|---|---|---|---|---|---|---|
| crd | standard default | embedding | 49 | 71.4% | 83.7% | 91.8% |
| crd | standard tuned | embedding | 49 | 95.9% | 95.9% | 95.9% |
| crd | standard tuned | hybrid | 49 | 95.9% | 95.9% | 95.9% |
| crd | standard tuned | keyword | 49 | 100.0% | 100.0% | 98.0% |
| crd | jsonrag default | dense | 49 | 67.3% | 69.4% | 89.8% |
| crd | jsonrag default | hybrid 0.5 | 49 | 73.5% | 81.6% | 98.0% |
| crd | jsonrag default | hybrid 0.75 | 49 | 71.4% | 75.5% | 93.9% |
| crd | jsonrag default | lexical | 49 | 81.6% | 83.7% | 95.9% |
| crd | jsonrag tuned | dense | 49 | 67.3% | 69.4% | 89.8% |
| crd | jsonrag tuned | hybrid 0.5 | 49 | 73.5% | 81.6% | 98.0% |
| crd | jsonrag tuned | hybrid 0.75 | 49 | 71.4% | 75.5% | 93.9% |
| crd | jsonrag tuned | lexical | 49 | 81.6% | 83.7% | 95.9% |
| cyclonedx | standard default | embedding | 54 | 66.7% | 70.4% | 46.3% |
| cyclonedx | standard tuned | embedding | 54 | 94.4% | 96.3% | 77.8% |
| cyclonedx | standard tuned | hybrid | 54 | 94.4% | 98.1% | 79.6% |
| cyclonedx | standard tuned | keyword | 54 | 90.7% | 96.3% | 81.5% |
| cyclonedx | jsonrag default | dense | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag default | hybrid 0.5 | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag default | hybrid 0.75 | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag default | lexical | 54 | 94.4% | 96.3% | 81.5% |
| cyclonedx | jsonrag tuned | dense | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag tuned | hybrid 0.5 | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag tuned | hybrid 0.75 | 54 | 100.0% | 100.0% | 81.5% |
| cyclonedx | jsonrag tuned | lexical | 54 | 94.4% | 96.3% | 81.5% |
| geojson | standard default | embedding | 49 | 67.3% | 73.5% | 93.9% |
| geojson | standard tuned | embedding | 49 | 69.4% | 83.7% | 83.7% |
| geojson | standard tuned | hybrid | 49 | 79.6% | 87.8% | 87.8% |
| geojson | standard tuned | keyword | 49 | 79.6% | 83.7% | 89.8% |
| geojson | jsonrag default | dense | 49 | 65.3% | 91.8% | 59.2% |
| geojson | jsonrag default | hybrid 0.5 | 49 | 93.9% | 98.0% | 75.5% |
| geojson | jsonrag default | hybrid 0.75 | 49 | 79.6% | 98.0% | 65.3% |
| geojson | jsonrag default | lexical | 49 | 93.9% | 95.9% | 75.5% |
| geojson | jsonrag tuned | dense | 49 | 65.3% | 91.8% | 59.2% |
| geojson | jsonrag tuned | hybrid 0.5 | 49 | 93.9% | 98.0% | 75.5% |
| geojson | jsonrag tuned | hybrid 0.75 | 49 | 79.6% | 98.0% | 65.3% |
| geojson | jsonrag tuned | lexical | 49 | 93.9% | 95.9% | 75.5% |
| openapi-large | standard default | embedding | 138 | 50.0% | 56.5% | 59.4% |
| openapi-large | standard tuned | embedding | 138 | 58.0% | 62.3% | 63.8% |
| openapi-large | standard tuned | hybrid | 138 | 60.9% | 66.7% | 65.9% |
| openapi-large | standard tuned | keyword | 138 | 44.2% | 54.3% | 57.2% |
| openapi-large | jsonrag default | dense | 138 | 65.2% | 68.1% | 66.7% |
| openapi-large | jsonrag default | hybrid 0.5 | 138 | 62.3% | 66.7% | 66.7% |
| openapi-large | jsonrag default | hybrid 0.75 | 138 | 65.9% | 71.0% | 69.6% |
| openapi-large | jsonrag default | lexical | 138 | 52.9% | 60.9% | 54.3% |
| openapi-large | jsonrag tuned | dense | 138 | 65.2% | 68.1% | 66.7% |
| openapi-large | jsonrag tuned | hybrid 0.5 | 138 | 62.3% | 66.7% | 66.7% |
| openapi-large | jsonrag tuned | hybrid 0.75 | 138 | 65.9% | 71.0% | 69.6% |
| openapi-large | jsonrag tuned | lexical | 138 | 52.9% | 60.9% | 54.3% |
| openapi-small | standard default | embedding | 504 | 59.3% | 81.2% | 94.0% |
| openapi-small | standard tuned | embedding | 504 | 63.9% | 85.7% | 94.4% |
| openapi-small | standard tuned | hybrid | 504 | 64.3% | 87.7% | 95.4% |
| openapi-small | standard tuned | keyword | 504 | 60.9% | 83.3% | 92.9% |
| openapi-small | jsonrag default | dense | 328 | 83.5% | 89.6% | 94.8% |
| openapi-small | jsonrag default | hybrid 0.5 | 328 | 81.1% | 89.0% | 93.3% |
| openapi-small | jsonrag default | hybrid 0.75 | 328 | 82.6% | 90.5% | 94.2% |
| openapi-small | jsonrag default | lexical | 328 | 72.3% | 82.6% | 87.5% |
| openapi-small | jsonrag tuned | dense | 328 | 83.5% | 89.6% | 94.8% |
| openapi-small | jsonrag tuned | hybrid 0.5 | 328 | 81.1% | 89.0% | 93.3% |
| openapi-small | jsonrag tuned | hybrid 0.75 | 328 | 82.6% | 90.5% | 94.2% |
| openapi-small | jsonrag tuned | lexical | 328 | 72.3% | 82.6% | 87.5% |

#### On run 0's drawn questions

| format | column | ranking | questions | recall@5 | recall@10 | every field |
|---|---|---|---|---|---|---|
| crd | standard default | embedding | 32 | 59.4% | 78.1% | 87.5% |
| crd | standard tuned | embedding | 32 | 93.8% | 93.8% | 93.8% |
| crd | standard tuned | hybrid | 32 | 93.8% | 93.8% | 93.8% |
| crd | standard tuned | keyword | 32 | 100.0% | 100.0% | 96.9% |
| crd | jsonrag default | dense | 32 | 56.2% | 56.2% | 84.4% |
| crd | jsonrag default | hybrid 0.5 | 32 | 65.6% | 75.0% | 96.9% |
| crd | jsonrag default | hybrid 0.75 | 32 | 62.5% | 65.6% | 90.6% |
| crd | jsonrag default | lexical | 32 | 75.0% | 78.1% | 93.8% |
| crd | jsonrag tuned | dense | 32 | 56.2% | 56.2% | 84.4% |
| crd | jsonrag tuned | hybrid 0.5 | 32 | 65.6% | 75.0% | 96.9% |
| crd | jsonrag tuned | hybrid 0.75 | 32 | 62.5% | 65.6% | 90.6% |
| crd | jsonrag tuned | lexical | 32 | 75.0% | 78.1% | 93.8% |
| cyclonedx | standard default | embedding | 32 | 65.6% | 68.8% | 37.5% |
| cyclonedx | standard tuned | embedding | 32 | 96.9% | 96.9% | 71.9% |
| cyclonedx | standard tuned | hybrid | 32 | 96.9% | 100.0% | 71.9% |
| cyclonedx | standard tuned | keyword | 32 | 90.6% | 93.8% | 75.0% |
| cyclonedx | jsonrag default | dense | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag default | hybrid 0.5 | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag default | hybrid 0.75 | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag default | lexical | 32 | 90.6% | 93.8% | 75.0% |
| cyclonedx | jsonrag tuned | dense | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag tuned | hybrid 0.5 | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag tuned | hybrid 0.75 | 32 | 100.0% | 100.0% | 75.0% |
| cyclonedx | jsonrag tuned | lexical | 32 | 90.6% | 93.8% | 75.0% |
| geojson | standard default | embedding | 32 | 68.8% | 75.0% | 93.8% |
| geojson | standard tuned | embedding | 32 | 78.1% | 90.6% | 81.2% |
| geojson | standard tuned | hybrid | 32 | 84.4% | 90.6% | 84.4% |
| geojson | standard tuned | keyword | 32 | 78.1% | 81.2% | 84.4% |
| geojson | jsonrag default | dense | 32 | 65.6% | 90.6% | 53.1% |
| geojson | jsonrag default | hybrid 0.5 | 32 | 96.9% | 100.0% | 68.8% |
| geojson | jsonrag default | hybrid 0.75 | 32 | 84.4% | 96.9% | 56.2% |
| geojson | jsonrag default | lexical | 32 | 93.8% | 96.9% | 68.8% |
| geojson | jsonrag tuned | dense | 32 | 65.6% | 90.6% | 53.1% |
| geojson | jsonrag tuned | hybrid 0.5 | 32 | 96.9% | 100.0% | 68.8% |
| geojson | jsonrag tuned | hybrid 0.75 | 32 | 84.4% | 96.9% | 56.2% |
| geojson | jsonrag tuned | lexical | 32 | 93.8% | 96.9% | 68.8% |
| openapi-large | standard default | embedding | 32 | 40.6% | 46.9% | 37.5% |
| openapi-large | standard tuned | embedding | 32 | 50.0% | 53.1% | 40.6% |
| openapi-large | standard tuned | hybrid | 32 | 59.4% | 59.4% | 46.9% |
| openapi-large | standard tuned | keyword | 32 | 46.9% | 59.4% | 53.1% |
| openapi-large | jsonrag default | dense | 32 | 53.1% | 53.1% | 31.2% |
| openapi-large | jsonrag default | hybrid 0.5 | 32 | 53.1% | 56.2% | 40.6% |
| openapi-large | jsonrag default | hybrid 0.75 | 32 | 53.1% | 59.4% | 43.8% |
| openapi-large | jsonrag default | lexical | 32 | 50.0% | 50.0% | 34.4% |
| openapi-large | jsonrag tuned | dense | 32 | 53.1% | 53.1% | 31.2% |
| openapi-large | jsonrag tuned | hybrid 0.5 | 32 | 53.1% | 56.2% | 40.6% |
| openapi-large | jsonrag tuned | hybrid 0.75 | 32 | 53.1% | 59.4% | 43.8% |
| openapi-large | jsonrag tuned | lexical | 32 | 50.0% | 50.0% | 34.4% |
| openapi-small | standard default | embedding | 32 | 75.0% | 81.2% | 90.6% |
| openapi-small | standard tuned | embedding | 32 | 84.4% | 87.5% | 96.9% |
| openapi-small | standard tuned | hybrid | 32 | 87.5% | 87.5% | 96.9% |
| openapi-small | standard tuned | keyword | 32 | 75.0% | 87.5% | 96.9% |
| openapi-small | jsonrag default | dense | 32 | 84.4% | 90.6% | 87.5% |
| openapi-small | jsonrag default | hybrid 0.5 | 32 | 84.4% | 90.6% | 87.5% |
| openapi-small | jsonrag default | hybrid 0.75 | 32 | 84.4% | 93.8% | 87.5% |
| openapi-small | jsonrag default | lexical | 32 | 78.1% | 93.8% | 78.1% |
| openapi-small | jsonrag tuned | dense | 32 | 84.4% | 90.6% | 87.5% |
| openapi-small | jsonrag tuned | hybrid 0.5 | 32 | 84.4% | 90.6% | 87.5% |
| openapi-small | jsonrag tuned | hybrid 0.75 | 32 | 84.4% | 93.8% | 87.5% |
| openapi-small | jsonrag tuned | lexical | 32 | 78.1% | 93.8% | 78.1% |

#### On questions run 0 never drew

| format | column | ranking | questions | recall@5 | recall@10 | every field |
|---|---|---|---|---|---|---|
| crd | standard default | embedding | 17 | 94.1% | 94.1% | 100.0% |
| crd | standard tuned | embedding | 17 | 100.0% | 100.0% | 100.0% |
| crd | standard tuned | hybrid | 17 | 100.0% | 100.0% | 100.0% |
| crd | standard tuned | keyword | 17 | 100.0% | 100.0% | 100.0% |
| crd | jsonrag default | dense | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag default | hybrid 0.5 | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag default | hybrid 0.75 | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag default | lexical | 17 | 94.1% | 94.1% | 100.0% |
| crd | jsonrag tuned | dense | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag tuned | hybrid 0.5 | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag tuned | hybrid 0.75 | 17 | 88.2% | 94.1% | 100.0% |
| crd | jsonrag tuned | lexical | 17 | 94.1% | 94.1% | 100.0% |
| cyclonedx | standard default | embedding | 22 | 68.2% | 72.7% | 59.1% |
| cyclonedx | standard tuned | embedding | 22 | 90.9% | 95.5% | 86.4% |
| cyclonedx | standard tuned | hybrid | 22 | 90.9% | 95.5% | 90.9% |
| cyclonedx | standard tuned | keyword | 22 | 90.9% | 100.0% | 90.9% |
| cyclonedx | jsonrag default | dense | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag default | hybrid 0.5 | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag default | hybrid 0.75 | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag default | lexical | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag tuned | dense | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag tuned | hybrid 0.5 | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag tuned | hybrid 0.75 | 22 | 100.0% | 100.0% | 90.9% |
| cyclonedx | jsonrag tuned | lexical | 22 | 100.0% | 100.0% | 90.9% |
| geojson | standard default | embedding | 17 | 64.7% | 70.6% | 94.1% |
| geojson | standard tuned | embedding | 17 | 52.9% | 70.6% | 88.2% |
| geojson | standard tuned | hybrid | 17 | 70.6% | 82.4% | 94.1% |
| geojson | standard tuned | keyword | 17 | 82.4% | 88.2% | 100.0% |
| geojson | jsonrag default | dense | 17 | 64.7% | 94.1% | 70.6% |
| geojson | jsonrag default | hybrid 0.5 | 17 | 88.2% | 94.1% | 88.2% |
| geojson | jsonrag default | hybrid 0.75 | 17 | 70.6% | 100.0% | 82.4% |
| geojson | jsonrag default | lexical | 17 | 94.1% | 94.1% | 88.2% |
| geojson | jsonrag tuned | dense | 17 | 64.7% | 94.1% | 70.6% |
| geojson | jsonrag tuned | hybrid 0.5 | 17 | 88.2% | 94.1% | 88.2% |
| geojson | jsonrag tuned | hybrid 0.75 | 17 | 70.6% | 100.0% | 82.4% |
| geojson | jsonrag tuned | lexical | 17 | 94.1% | 94.1% | 88.2% |
| openapi-large | standard default | embedding | 106 | 52.8% | 59.4% | 66.0% |
| openapi-large | standard tuned | embedding | 106 | 60.4% | 65.1% | 70.8% |
| openapi-large | standard tuned | hybrid | 106 | 61.3% | 68.9% | 71.7% |
| openapi-large | standard tuned | keyword | 106 | 43.4% | 52.8% | 58.5% |
| openapi-large | jsonrag default | dense | 106 | 68.9% | 72.6% | 77.4% |
| openapi-large | jsonrag default | hybrid 0.5 | 106 | 65.1% | 69.8% | 74.5% |
| openapi-large | jsonrag default | hybrid 0.75 | 106 | 69.8% | 74.5% | 77.4% |
| openapi-large | jsonrag default | lexical | 106 | 53.8% | 64.2% | 60.4% |
| openapi-large | jsonrag tuned | dense | 106 | 68.9% | 72.6% | 77.4% |
| openapi-large | jsonrag tuned | hybrid 0.5 | 106 | 65.1% | 69.8% | 74.5% |
| openapi-large | jsonrag tuned | hybrid 0.75 | 106 | 69.8% | 74.5% | 77.4% |
| openapi-large | jsonrag tuned | lexical | 106 | 53.8% | 64.2% | 60.4% |
| openapi-small | standard default | embedding | 472 | 58.3% | 81.1% | 94.3% |
| openapi-small | standard tuned | embedding | 472 | 62.5% | 85.6% | 94.3% |
| openapi-small | standard tuned | hybrid | 472 | 62.7% | 87.7% | 95.3% |
| openapi-small | standard tuned | keyword | 472 | 60.0% | 83.1% | 92.6% |
| openapi-small | jsonrag default | dense | 296 | 83.4% | 89.5% | 95.6% |
| openapi-small | jsonrag default | hybrid 0.5 | 296 | 80.7% | 88.9% | 93.9% |
| openapi-small | jsonrag default | hybrid 0.75 | 296 | 82.4% | 90.2% | 94.9% |
| openapi-small | jsonrag default | lexical | 296 | 71.6% | 81.4% | 88.5% |
| openapi-small | jsonrag tuned | dense | 296 | 83.4% | 89.5% | 95.6% |
| openapi-small | jsonrag tuned | hybrid 0.5 | 296 | 80.7% | 88.9% | 93.9% |
| openapi-small | jsonrag tuned | hybrid 0.75 | 296 | 82.4% | 90.2% | 94.9% |
| openapi-small | jsonrag tuned | lexical | 296 | 71.6% | 81.4% | 88.5% |

## Where jsonrag loses

### On all questions (365 questions)

| format | kind | model | rival | questions | jsonrag tuned with tools | rival | rival over |
|---|---|---|---|---|---|---|---|
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 12 | 75.0% | 83.3% | 12 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard default | 12 | 75.0% | 75.0% | 12 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 12 | 75.0% | 75.0% | 12 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | whole document | 12 | 75.0% | 75.0% | 12 |
| crd | absent_null | openai/gpt-oss-20b | jq agent | 12 | 58.3% | 66.7% | 12 |
| crd | absent_null | openai/gpt-oss-20b | whole document | 12 | 58.3% | 58.3% | 12 |
| crd | count_list | openai/gpt-oss-20b | standard tuned | 16 | 25.0% | 31.2% | 16 |
| crd | count_list | openai/gpt-oss-20b | jq agent | 16 | 25.0% | 25.0% | 16 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 9 | 100.0% | 100.0% | 9 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 9 | 100.0% | 100.0% | 9 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 9 | 100.0% | 100.0% | 9 |
| crd | deep_fact | openai/gpt-oss-20b | standard tuned | 9 | 100.0% | 100.0% | 9 |
| crd | deep_fact | openai/gpt-oss-20b | standard default | 9 | 100.0% | 100.0% | 9 |
| crd | deep_fact | openai/gpt-oss-20b | whole document | 9 | 100.0% | 100.0% | 9 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 7 | 100.0% | 100.0% | 7 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | whole document | 7 | 100.0% | 100.0% | 7 |
| crd | find_unit | openai/gpt-oss-20b | jq agent | 7 | 100.0% | 100.0% | 7 |
| crd | join | deepseek/deepseek-v4.1-flash | standard tuned | 9 | 100.0% | 100.0% | 9 |
| crd | join | deepseek/deepseek-v4.1-flash | standard default | 9 | 100.0% | 100.0% | 9 |
| crd | join | deepseek/deepseek-v4.1-flash | jq agent | 9 | 100.0% | 100.0% | 9 |
| crd | join | deepseek/deepseek-v4.1-flash | whole document | 9 | 100.0% | 100.0% | 9 |
| crd | join | openai/gpt-oss-20b | standard tuned | 9 | 55.6% | 100.0% | 9 |
| crd | join | openai/gpt-oss-20b | standard default | 9 | 55.6% | 77.8% | 9 |
| crd | join | openai/gpt-oss-20b | jq agent | 9 | 55.6% | 88.9% | 9 |
| crd | join | openai/gpt-oss-20b | whole document | 9 | 55.6% | 100.0% | 9 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard default | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard tuned | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard default | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | absent_null | openai/gpt-oss-20b | jq agent | 9 | 100.0% | 100.0% | 9 |
| cyclonedx | count_list | deepseek/deepseek-v4.1-flash | jq agent | 10 | 50.0% | 70.0% | 10 |
| cyclonedx | count_list | openai/gpt-oss-20b | jq agent | 10 | 20.0% | 30.0% | 10 |
| cyclonedx | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 11 | 90.9% | 100.0% | 11 |
| cyclonedx | deep_fact | openai/gpt-oss-20b | standard tuned | 11 | 81.8% | 81.8% | 11 |
| cyclonedx | deep_fact | openai/gpt-oss-20b | jq agent | 11 | 81.8% | 81.8% | 11 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 100.0% | 100.0% | 16 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 16 | 100.0% | 100.0% | 16 |
| cyclonedx | find_unit | openai/gpt-oss-20b | standard tuned | 16 | 56.2% | 62.5% | 16 |
| cyclonedx | join | deepseek/deepseek-v4.1-flash | jq agent | 10 | 80.0% | 80.0% | 10 |
| cyclonedx | join | openai/gpt-oss-20b | standard tuned | 10 | 40.0% | 60.0% | 10 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 11 | 81.8% | 100.0% | 11 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | standard default | 11 | 81.8% | 90.9% | 11 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 11 | 81.8% | 90.9% | 11 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 6.2% | 6.2% | 16 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | standard default | 16 | 6.2% | 18.8% | 16 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | jq agent | 16 | 6.2% | 37.5% | 16 |
| fhir | count_list | openai/gpt-oss-20b | standard tuned | 16 | 0.0% | 6.2% | 16 |
| fhir | count_list | openai/gpt-oss-20b | standard default | 16 | 0.0% | 6.2% | 16 |
| fhir | count_list | openai/gpt-oss-20b | jq agent | 16 | 0.0% | 6.2% | 16 |
| fhir | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 16 | 43.8% | 68.8% | 16 |
| fhir | deep_fact | openai/gpt-oss-20b | standard tuned | 16 | 25.0% | 25.0% | 16 |
| fhir | deep_fact | openai/gpt-oss-20b | standard default | 16 | 25.0% | 25.0% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 0.0% | 0.0% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | standard default | 16 | 0.0% | 43.8% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 16 | 0.0% | 6.2% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | standard tuned | 16 | 0.0% | 12.5% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | standard default | 16 | 0.0% | 6.2% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | jq agent | 16 | 0.0% | 0.0% | 16 |
| fhir | join | deepseek/deepseek-v4.1-flash | jq agent | 16 | 56.2% | 81.2% | 16 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 9 | 100.0% | 100.0% | 9 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard default | 9 | 100.0% | 100.0% | 9 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 9 | 100.0% | 100.0% | 9 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | whole document | 9 | 100.0% | 100.0% | 9 |
| geojson | absent_null | openai/gpt-oss-20b | standard default | 9 | 100.0% | 100.0% | 9 |
| geojson | absent_null | openai/gpt-oss-20b | jq agent | 9 | 100.0% | 100.0% | 9 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | jq agent | 9 | 77.8% | 100.0% | 9 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | whole document | 9 | 77.8% | 88.9% | 9 |
| geojson | count_list | openai/gpt-oss-20b | jq agent | 9 | 44.4% | 77.8% | 9 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 16 | 75.0% | 75.0% | 16 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 16 | 75.0% | 87.5% | 16 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 16 | 75.0% | 93.8% | 16 |
| geojson | deep_fact | openai/gpt-oss-20b | standard default | 16 | 62.5% | 68.8% | 16 |
| geojson | deep_fact | openai/gpt-oss-20b | jq agent | 16 | 62.5% | 87.5% | 16 |
| geojson | deep_fact | openai/gpt-oss-20b | whole document | 16 | 62.5% | 87.5% | 16 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 10 | 100.0% | 100.0% | 10 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 10 | 100.0% | 100.0% | 10 |
| geojson | find_unit | openai/gpt-oss-20b | standard tuned | 10 | 90.0% | 90.0% | 10 |
| geojson | find_unit | openai/gpt-oss-20b | whole document | 10 | 90.0% | 100.0% | 10 |
| geojson | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 100.0% | 8 |
| geojson | join | deepseek/deepseek-v4.1-flash | whole document | 8 | 75.0% | 100.0% | 8 |
| geojson | join | openai/gpt-oss-20b | jq agent | 8 | 50.0% | 100.0% | 8 |
| geojson | join | openai/gpt-oss-20b | whole document | 8 | 50.0% | 100.0% | 8 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 10 | 80.0% | 90.0% | 10 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard default | 10 | 80.0% | 90.0% | 10 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 10 | 80.0% | 100.0% | 10 |
| openapi-large | count_list | deepseek/deepseek-v4.1-flash | jq agent | 14 | 85.7% | 100.0% | 14 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 12.5% | 12.5% | 16 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 16 | 12.5% | 12.5% | 16 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 16 | 12.5% | 18.8% | 16 |
| openapi-large | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 16 | 81.2% | 87.5% | 16 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | standard tuned | 10 | 70.0% | 70.0% | 10 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | jq agent | 10 | 70.0% | 80.0% | 10 |
| openapi-large | join | openai/gpt-oss-20b | standard tuned | 10 | 30.0% | 30.0% | 10 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 10 | 90.0% | 90.0% | 10 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 10 | 90.0% | 90.0% | 10 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | whole document | 10 | 90.0% | 90.0% | 10 |
| openapi-small | absent_null | openai/gpt-oss-20b | standard tuned | 10 | 90.0% | 100.0% | 10 |
| openapi-small | absent_null | openai/gpt-oss-20b | jq agent | 10 | 90.0% | 90.0% | 10 |
| openapi-small | count_list | deepseek/deepseek-v4.1-flash | jq agent | 12 | 75.0% | 91.7% | 12 |
| openapi-small | count_list | openai/gpt-oss-20b | standard tuned | 12 | 41.7% | 41.7% | 12 |
| openapi-small | count_list | openai/gpt-oss-20b | jq agent | 12 | 41.7% | 50.0% | 12 |
| openapi-small | count_list | openai/gpt-oss-20b | whole document | 12 | 41.7% | 66.7% | 12 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 25.0% | 31.2% | 16 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 16 | 25.0% | 31.2% | 16 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 16 | 25.0% | 31.2% | 16 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 16 | 25.0% | 35.7% | 14 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard tuned | 16 | 25.0% | 25.0% | 16 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard default | 16 | 25.0% | 25.0% | 16 |
| openapi-small | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 93.8% | 93.8% | 16 |
| openapi-small | find_unit | openai/gpt-oss-20b | standard tuned | 16 | 62.5% | 62.5% | 16 |
| openapi-small | find_unit | openai/gpt-oss-20b | standard default | 16 | 62.5% | 68.8% | 16 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard tuned | 9 | 77.8% | 77.8% | 9 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard default | 9 | 77.8% | 77.8% | 9 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | jq agent | 9 | 77.8% | 77.8% | 9 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | whole document | 9 | 77.8% | 77.8% | 9 |
| openapi-small | join | openai/gpt-oss-20b | standard default | 9 | 44.4% | 55.6% | 9 |

### On run 0's drawn questions (198 questions)

| format | kind | model | rival | questions | jsonrag tuned with tools | rival | rival over |
|---|---|---|---|---|---|---|---|
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 75.0% | 87.5% | 8 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard default | 8 | 75.0% | 75.0% | 8 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 75.0% | 8 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | whole document | 8 | 75.0% | 75.0% | 8 |
| crd | absent_null | openai/gpt-oss-20b | jq agent | 8 | 50.0% | 62.5% | 8 |
| crd | absent_null | openai/gpt-oss-20b | whole document | 8 | 50.0% | 62.5% | 8 |
| crd | count_list | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 0.0% | 0.0% | 8 |
| crd | count_list | deepseek/deepseek-v4.1-flash | standard default | 8 | 0.0% | 12.5% | 8 |
| crd | count_list | deepseek/deepseek-v4.1-flash | jq agent | 8 | 0.0% | 12.5% | 8 |
| crd | count_list | deepseek/deepseek-v4.1-flash | whole document | 8 | 0.0% | 14.3% | 7 |
| crd | count_list | openai/gpt-oss-20b | standard tuned | 8 | 12.5% | 12.5% | 8 |
| crd | count_list | openai/gpt-oss-20b | standard default | 8 | 12.5% | 12.5% | 8 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 100.0% | 100.0% | 8 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 8 | 100.0% | 100.0% | 8 |
| crd | deep_fact | openai/gpt-oss-20b | standard tuned | 8 | 100.0% | 100.0% | 8 |
| crd | deep_fact | openai/gpt-oss-20b | standard default | 8 | 100.0% | 100.0% | 8 |
| crd | deep_fact | openai/gpt-oss-20b | whole document | 8 | 100.0% | 100.0% | 8 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 6 | 100.0% | 100.0% | 6 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | whole document | 6 | 100.0% | 100.0% | 6 |
| crd | find_unit | openai/gpt-oss-20b | jq agent | 6 | 100.0% | 100.0% | 6 |
| crd | join | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| crd | join | deepseek/deepseek-v4.1-flash | standard default | 8 | 100.0% | 100.0% | 8 |
| crd | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| crd | join | deepseek/deepseek-v4.1-flash | whole document | 8 | 100.0% | 100.0% | 8 |
| crd | join | openai/gpt-oss-20b | standard tuned | 8 | 62.5% | 100.0% | 8 |
| crd | join | openai/gpt-oss-20b | standard default | 8 | 62.5% | 75.0% | 8 |
| crd | join | openai/gpt-oss-20b | jq agent | 8 | 62.5% | 87.5% | 8 |
| crd | join | openai/gpt-oss-20b | whole document | 8 | 62.5% | 100.0% | 8 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard default | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard tuned | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard default | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | absent_null | openai/gpt-oss-20b | jq agent | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | count_list | deepseek/deepseek-v4.1-flash | jq agent | 8 | 62.5% | 75.0% | 8 |
| cyclonedx | count_list | openai/gpt-oss-20b | jq agent | 8 | 25.0% | 25.0% | 8 |
| cyclonedx | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 87.5% | 87.5% | 8 |
| cyclonedx | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 100.0% | 8 |
| cyclonedx | deep_fact | openai/gpt-oss-20b | standard tuned | 8 | 75.0% | 87.5% | 8 |
| cyclonedx | deep_fact | openai/gpt-oss-20b | jq agent | 8 | 75.0% | 87.5% | 8 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | find_unit | openai/gpt-oss-20b | standard tuned | 8 | 50.0% | 75.0% | 8 |
| cyclonedx | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 75.0% | 8 |
| cyclonedx | join | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 50.0% | 8 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard default | 8 | 100.0% | 100.0% | 8 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | whole document | 8 | 100.0% | 100.0% | 8 |
| geojson | absent_null | openai/gpt-oss-20b | standard default | 8 | 100.0% | 100.0% | 8 |
| geojson | absent_null | openai/gpt-oss-20b | jq agent | 8 | 100.0% | 100.0% | 8 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 100.0% | 8 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | whole document | 8 | 75.0% | 87.5% | 8 |
| geojson | count_list | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 37.5% | 8 |
| geojson | count_list | openai/gpt-oss-20b | jq agent | 8 | 37.5% | 75.0% | 8 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 87.5% | 87.5% | 8 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 87.5% | 8 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 8 | 87.5% | 100.0% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | standard default | 8 | 75.0% | 75.0% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | jq agent | 8 | 75.0% | 75.0% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | whole document | 8 | 75.0% | 100.0% | 8 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | whole document | 8 | 100.0% | 100.0% | 8 |
| geojson | find_unit | openai/gpt-oss-20b | standard tuned | 8 | 87.5% | 87.5% | 8 |
| geojson | find_unit | openai/gpt-oss-20b | whole document | 8 | 87.5% | 100.0% | 8 |
| geojson | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 100.0% | 8 |
| geojson | join | deepseek/deepseek-v4.1-flash | whole document | 8 | 75.0% | 100.0% | 8 |
| geojson | join | openai/gpt-oss-20b | jq agent | 8 | 50.0% | 100.0% | 8 |
| geojson | join | openai/gpt-oss-20b | whole document | 8 | 50.0% | 100.0% | 8 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 75.0% | 87.5% | 8 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard default | 8 | 75.0% | 87.5% | 8 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 100.0% | 8 |
| openapi-large | absent_null | openai/gpt-oss-20b | standard default | 8 | 75.0% | 75.0% | 8 |
| openapi-large | count_list | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 100.0% | 8 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 0.0% | 0.0% | 8 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 0.0% | 0.0% | 8 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 0.0% | 12.5% | 8 |
| openapi-large | deep_fact | openai/gpt-oss-20b | standard tuned | 8 | 0.0% | 0.0% | 8 |
| openapi-large | deep_fact | openai/gpt-oss-20b | standard default | 8 | 0.0% | 0.0% | 8 |
| openapi-large | deep_fact | openai/gpt-oss-20b | jq agent | 8 | 0.0% | 0.0% | 8 |
| openapi-large | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 100.0% | 8 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 62.5% | 62.5% | 8 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 62.5% | 75.0% | 8 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 87.5% | 87.5% | 8 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 87.5% | 8 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | whole document | 8 | 87.5% | 87.5% | 8 |
| openapi-small | absent_null | openai/gpt-oss-20b | standard tuned | 8 | 87.5% | 100.0% | 8 |
| openapi-small | absent_null | openai/gpt-oss-20b | jq agent | 8 | 87.5% | 87.5% | 8 |
| openapi-small | count_list | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 100.0% | 8 |
| openapi-small | count_list | openai/gpt-oss-20b | standard tuned | 8 | 50.0% | 62.5% | 8 |
| openapi-small | count_list | openai/gpt-oss-20b | jq agent | 8 | 50.0% | 62.5% | 8 |
| openapi-small | count_list | openai/gpt-oss-20b | whole document | 8 | 50.0% | 75.0% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard default | 8 | 37.5% | 37.5% | 8 |
| openapi-small | deep_fact | openai/gpt-oss-20b | whole document | 8 | 37.5% | 37.5% | 8 |
| openapi-small | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 75.0% | 75.0% | 8 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard default | 8 | 75.0% | 75.0% | 8 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 75.0% | 8 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | whole document | 8 | 75.0% | 75.0% | 8 |
| openapi-small | join | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 37.5% | 8 |
| openapi-small | join | openai/gpt-oss-20b | standard default | 8 | 37.5% | 50.0% | 8 |

### On questions run 0 never drew (167 questions)

| format | kind | model | rival | questions | jsonrag tuned with tools | rival | rival over |
|---|---|---|---|---|---|---|---|
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 4 | 75.0% | 75.0% | 4 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | standard default | 4 | 75.0% | 75.0% | 4 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 4 | 75.0% | 75.0% | 4 |
| crd | absent_null | deepseek/deepseek-v4.1-flash | whole document | 4 | 75.0% | 75.0% | 4 |
| crd | absent_null | openai/gpt-oss-20b | standard tuned | 4 | 75.0% | 75.0% | 4 |
| crd | absent_null | openai/gpt-oss-20b | jq agent | 4 | 75.0% | 75.0% | 4 |
| crd | count_list | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 50.0% | 8 |
| crd | count_list | openai/gpt-oss-20b | jq agent | 8 | 37.5% | 50.0% | 8 |
| crd | count_list | openai/gpt-oss-20b | whole document | 8 | 37.5% | 37.5% | 8 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | openai/gpt-oss-20b | standard tuned | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | openai/gpt-oss-20b | standard default | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | openai/gpt-oss-20b | jq agent | 1 | 100.0% | 100.0% | 1 |
| crd | deep_fact | openai/gpt-oss-20b | whole document | 1 | 100.0% | 100.0% | 1 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| crd | find_unit | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| crd | find_unit | openai/gpt-oss-20b | jq agent | 1 | 100.0% | 100.0% | 1 |
| crd | find_unit | openai/gpt-oss-20b | whole document | 1 | 100.0% | 100.0% | 1 |
| crd | join | deepseek/deepseek-v4.1-flash | standard tuned | 1 | 100.0% | 100.0% | 1 |
| crd | join | deepseek/deepseek-v4.1-flash | standard default | 1 | 100.0% | 100.0% | 1 |
| crd | join | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| crd | join | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| crd | join | openai/gpt-oss-20b | standard tuned | 1 | 0.0% | 100.0% | 1 |
| crd | join | openai/gpt-oss-20b | standard default | 1 | 0.0% | 100.0% | 1 |
| crd | join | openai/gpt-oss-20b | jq agent | 1 | 0.0% | 100.0% | 1 |
| crd | join | openai/gpt-oss-20b | whole document | 1 | 0.0% | 100.0% | 1 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | standard default | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard tuned | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | absent_null | openai/gpt-oss-20b | standard default | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | absent_null | openai/gpt-oss-20b | jq agent | 1 | 100.0% | 100.0% | 1 |
| cyclonedx | count_list | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 0.0% | 0.0% | 2 |
| cyclonedx | count_list | deepseek/deepseek-v4.1-flash | standard default | 2 | 0.0% | 0.0% | 2 |
| cyclonedx | count_list | deepseek/deepseek-v4.1-flash | jq agent | 2 | 0.0% | 50.0% | 2 |
| cyclonedx | count_list | openai/gpt-oss-20b | standard tuned | 2 | 0.0% | 0.0% | 2 |
| cyclonedx | count_list | openai/gpt-oss-20b | standard default | 2 | 0.0% | 0.0% | 2 |
| cyclonedx | count_list | openai/gpt-oss-20b | jq agent | 2 | 0.0% | 50.0% | 2 |
| cyclonedx | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 3 | 100.0% | 100.0% | 3 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 100.0% | 100.0% | 8 |
| cyclonedx | join | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 100.0% | 100.0% | 2 |
| cyclonedx | join | deepseek/deepseek-v4.1-flash | jq agent | 2 | 100.0% | 100.0% | 2 |
| cyclonedx | join | openai/gpt-oss-20b | standard tuned | 2 | 50.0% | 100.0% | 2 |
| cyclonedx | join | openai/gpt-oss-20b | jq agent | 2 | 50.0% | 50.0% | 2 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 11 | 81.8% | 100.0% | 11 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | standard default | 11 | 81.8% | 90.9% | 11 |
| fhir | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 11 | 81.8% | 90.9% | 11 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 6.2% | 6.2% | 16 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | standard default | 16 | 6.2% | 18.8% | 16 |
| fhir | count_list | deepseek/deepseek-v4.1-flash | jq agent | 16 | 6.2% | 37.5% | 16 |
| fhir | count_list | openai/gpt-oss-20b | standard tuned | 16 | 0.0% | 6.2% | 16 |
| fhir | count_list | openai/gpt-oss-20b | standard default | 16 | 0.0% | 6.2% | 16 |
| fhir | count_list | openai/gpt-oss-20b | jq agent | 16 | 0.0% | 6.2% | 16 |
| fhir | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 16 | 43.8% | 68.8% | 16 |
| fhir | deep_fact | openai/gpt-oss-20b | standard tuned | 16 | 25.0% | 25.0% | 16 |
| fhir | deep_fact | openai/gpt-oss-20b | standard default | 16 | 25.0% | 25.0% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 16 | 0.0% | 0.0% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | standard default | 16 | 0.0% | 43.8% | 16 |
| fhir | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 16 | 0.0% | 6.2% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | standard tuned | 16 | 0.0% | 12.5% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | standard default | 16 | 0.0% | 6.2% | 16 |
| fhir | find_unit | openai/gpt-oss-20b | jq agent | 16 | 0.0% | 0.0% | 16 |
| fhir | join | deepseek/deepseek-v4.1-flash | jq agent | 16 | 56.2% | 81.2% | 16 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | standard default | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | openai/gpt-oss-20b | standard tuned | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | openai/gpt-oss-20b | standard default | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | openai/gpt-oss-20b | jq agent | 1 | 100.0% | 100.0% | 1 |
| geojson | absent_null | openai/gpt-oss-20b | whole document | 1 | 100.0% | 100.0% | 1 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| geojson | count_list | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| geojson | count_list | openai/gpt-oss-20b | jq agent | 1 | 100.0% | 100.0% | 1 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 62.5% | 62.5% | 8 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 62.5% | 87.5% | 8 |
| geojson | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 8 | 62.5% | 87.5% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | standard default | 8 | 50.0% | 62.5% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | jq agent | 8 | 50.0% | 100.0% | 8 |
| geojson | deep_fact | openai/gpt-oss-20b | whole document | 8 | 50.0% | 75.0% | 8 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 100.0% | 100.0% | 2 |
| geojson | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 2 | 100.0% | 100.0% | 2 |
| geojson | find_unit | openai/gpt-oss-20b | standard tuned | 2 | 100.0% | 100.0% | 2 |
| geojson | find_unit | openai/gpt-oss-20b | jq agent | 2 | 100.0% | 100.0% | 2 |
| geojson | find_unit | openai/gpt-oss-20b | whole document | 2 | 100.0% | 100.0% | 2 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 100.0% | 100.0% | 2 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | standard default | 2 | 100.0% | 100.0% | 2 |
| openapi-large | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 2 | 100.0% | 100.0% | 2 |
| openapi-large | absent_null | openai/gpt-oss-20b | standard tuned | 2 | 50.0% | 50.0% | 2 |
| openapi-large | absent_null | openai/gpt-oss-20b | jq agent | 2 | 50.0% | 100.0% | 2 |
| openapi-large | count_list | deepseek/deepseek-v4.1-flash | jq agent | 6 | 83.3% | 100.0% | 6 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 25.0% | 25.0% | 8 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 25.0% | 25.0% | 8 |
| openapi-large | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 25.0% | 25.0% | 8 |
| openapi-large | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 75.0% | 75.0% | 8 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 100.0% | 100.0% | 2 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | standard default | 2 | 100.0% | 100.0% | 2 |
| openapi-large | join | deepseek/deepseek-v4.1-flash | jq agent | 2 | 100.0% | 100.0% | 2 |
| openapi-large | join | openai/gpt-oss-20b | standard tuned | 2 | 50.0% | 100.0% | 2 |
| openapi-large | join | openai/gpt-oss-20b | standard default | 2 | 50.0% | 100.0% | 2 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | standard tuned | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | standard default | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | jq agent | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | deepseek/deepseek-v4.1-flash | whole document | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | openai/gpt-oss-20b | standard tuned | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | openai/gpt-oss-20b | standard default | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | openai/gpt-oss-20b | jq agent | 2 | 100.0% | 100.0% | 2 |
| openapi-small | absent_null | openai/gpt-oss-20b | whole document | 2 | 100.0% | 100.0% | 2 |
| openapi-small | count_list | deepseek/deepseek-v4.1-flash | jq agent | 4 | 75.0% | 75.0% | 4 |
| openapi-small | count_list | openai/gpt-oss-20b | jq agent | 4 | 25.0% | 25.0% | 4 |
| openapi-small | count_list | openai/gpt-oss-20b | whole document | 4 | 25.0% | 50.0% | 4 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 12.5% | 25.0% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | standard default | 8 | 12.5% | 25.0% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | jq agent | 8 | 12.5% | 25.0% | 8 |
| openapi-small | deep_fact | deepseek/deepseek-v4.1-flash | whole document | 8 | 12.5% | 33.3% | 6 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard tuned | 8 | 12.5% | 12.5% | 8 |
| openapi-small | deep_fact | openai/gpt-oss-20b | standard default | 8 | 12.5% | 12.5% | 8 |
| openapi-small | deep_fact | openai/gpt-oss-20b | jq agent | 8 | 12.5% | 12.5% | 8 |
| openapi-small | find_unit | deepseek/deepseek-v4.1-flash | standard tuned | 8 | 87.5% | 87.5% | 8 |
| openapi-small | find_unit | deepseek/deepseek-v4.1-flash | jq agent | 8 | 87.5% | 87.5% | 8 |
| openapi-small | find_unit | deepseek/deepseek-v4.1-flash | whole document | 8 | 87.5% | 100.0% | 7 |
| openapi-small | find_unit | openai/gpt-oss-20b | standard tuned | 8 | 37.5% | 62.5% | 8 |
| openapi-small | find_unit | openai/gpt-oss-20b | standard default | 8 | 37.5% | 62.5% | 8 |
| openapi-small | find_unit | openai/gpt-oss-20b | whole document | 8 | 37.5% | 71.4% | 7 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard tuned | 1 | 100.0% | 100.0% | 1 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | standard default | 1 | 100.0% | 100.0% | 1 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | jq agent | 1 | 100.0% | 100.0% | 1 |
| openapi-small | join | deepseek/deepseek-v4.1-flash | whole document | 1 | 100.0% | 100.0% | 1 |
| openapi-small | join | openai/gpt-oss-20b | standard default | 1 | 100.0% | 100.0% | 1 |
| openapi-small | join | openai/gpt-oss-20b | whole document | 1 | 100.0% | 100.0% | 1 |

## Accuracy against tokens

### On all questions (365 questions)

| format | column | right rate | tokens per answer |
|---|---|---|---|
| crd | jq agent | 69.8% | 6899 |
| crd | jsonrag default | 65.1% | 6825 |
| crd | jsonrag tuned | 71.7% | 6798 |
| crd | jsonrag tuned with tools | 69.8% | 15867 |
| crd | standard default | 54.7% | 7366 |
| crd | standard tuned | 61.3% | 7329 |
| crd | whole document | 65.1% | 33810 |
| cyclonedx | jq agent | 67.0% | 7754 |
| cyclonedx | jsonrag default | 70.5% | 8467 |
| cyclonedx | jsonrag tuned | 70.5% | 8467 |
| cyclonedx | jsonrag tuned with tools | 72.3% | 22770 |
| cyclonedx | standard default | 28.6% | 8373 |
| cyclonedx | standard tuned | 67.0% | 8366 |
| cyclonedx | whole document | 0.0% | 0 |
| fhir | jq agent | 36.0% | 19314 |
| fhir | jsonrag default | 20.0% | 8251 |
| fhir | jsonrag tuned | 20.0% | 8251 |
| fhir | jsonrag tuned with tools | 32.7% | 82197 |
| fhir | standard default | 31.3% | 8116 |
| fhir | standard tuned | 29.3% | 8179 |
| fhir | whole document | 0.0% | 0 |
| geojson | jq agent | 92.3% | 4266 |
| geojson | jsonrag default | 63.5% | 8161 |
| geojson | jsonrag tuned | 63.5% | 8161 |
| geojson | jsonrag tuned with tools | 76.9% | 16488 |
| geojson | standard default | 52.9% | 8093 |
| geojson | standard tuned | 58.7% | 8192 |
| geojson | whole document | 87.5% | 16205 |
| openapi-large | jq agent | 43.9% | 18797 |
| openapi-large | jsonrag default | 40.2% | 8534 |
| openapi-large | jsonrag tuned | 40.2% | 8534 |
| openapi-large | jsonrag tuned with tools | 53.8% | 24539 |
| openapi-large | standard default | 29.5% | 8293 |
| openapi-large | standard tuned | 31.8% | 8323 |
| openapi-large | whole document | 0.0% | 0 |
| openapi-small | jq agent | 55.6% | 7180 |
| openapi-small | jsonrag default | 58.7% | 7951 |
| openapi-small | jsonrag tuned | 58.7% | 7917 |
| openapi-small | jsonrag tuned with tools | 60.3% | 15878 |
| openapi-small | standard default | 52.4% | 7842 |
| openapi-small | standard tuned | 58.7% | 7830 |
| openapi-small | whole document | 57.1% | 18064 |

### On run 0's drawn questions (198 questions)

| format | column | right rate | tokens per answer |
|---|---|---|---|
| crd | jq agent | 69.7% | 6568 |
| crd | jsonrag default | 68.4% | 7030 |
| crd | jsonrag tuned | 75.0% | 6967 |
| crd | jsonrag tuned with tools | 68.4% | 15310 |
| crd | standard default | 59.2% | 7587 |
| crd | standard tuned | 64.5% | 7440 |
| crd | whole document | 68.4% | 33042 |
| cyclonedx | jq agent | 68.8% | 7053 |
| cyclonedx | jsonrag default | 63.7% | 8469 |
| cyclonedx | jsonrag tuned | 63.7% | 8469 |
| cyclonedx | jsonrag tuned with tools | 71.2% | 25562 |
| cyclonedx | standard default | 32.5% | 8390 |
| cyclonedx | standard tuned | 66.2% | 8390 |
| cyclonedx | whole document | 0.0% | 0 |
| geojson | jq agent | 91.2% | 4417 |
| geojson | jsonrag default | 66.3% | 8171 |
| geojson | jsonrag tuned | 66.3% | 8171 |
| geojson | jsonrag tuned with tools | 78.8% | 16153 |
| geojson | standard default | 53.8% | 8088 |
| geojson | standard tuned | 61.3% | 8207 |
| geojson | whole document | 90.0% | 16212 |
| openapi-large | jq agent | 45.0% | 19797 |
| openapi-large | jsonrag default | 41.2% | 8526 |
| openapi-large | jsonrag tuned | 41.2% | 8526 |
| openapi-large | jsonrag tuned with tools | 51.2% | 24447 |
| openapi-large | standard default | 28.7% | 8292 |
| openapi-large | standard tuned | 31.2% | 8341 |
| openapi-large | whole document | 0.0% | 0 |
| openapi-small | jq agent | 61.3% | 6271 |
| openapi-small | jsonrag default | 60.0% | 7780 |
| openapi-small | jsonrag tuned | 62.5% | 7791 |
| openapi-small | jsonrag tuned with tools | 67.5% | 16434 |
| openapi-small | standard default | 56.2% | 7718 |
| openapi-small | standard tuned | 65.0% | 7698 |
| openapi-small | whole document | 60.0% | 16336 |

### On questions run 0 never drew (167 questions)

| format | column | right rate | tokens per answer |
|---|---|---|---|
| crd | jq agent | 70.0% | 7716 |
| crd | jsonrag default | 56.7% | 6308 |
| crd | jsonrag tuned | 63.3% | 6370 |
| crd | jsonrag tuned with tools | 73.3% | 17279 |
| crd | standard default | 43.3% | 6806 |
| crd | standard tuned | 53.3% | 7048 |
| crd | whole document | 56.7% | 35705 |
| cyclonedx | jq agent | 62.5% | 9508 |
| cyclonedx | jsonrag default | 87.5% | 8464 |
| cyclonedx | jsonrag tuned | 87.5% | 8464 |
| cyclonedx | jsonrag tuned with tools | 75.0% | 15792 |
| cyclonedx | standard default | 18.8% | 8331 |
| cyclonedx | standard tuned | 68.8% | 8308 |
| cyclonedx | whole document | 0.0% | 0 |
| fhir | jq agent | 36.0% | 19314 |
| fhir | jsonrag default | 20.0% | 8251 |
| fhir | jsonrag tuned | 20.0% | 8251 |
| fhir | jsonrag tuned with tools | 32.7% | 82197 |
| fhir | standard default | 31.3% | 8116 |
| fhir | standard tuned | 29.3% | 8179 |
| fhir | whole document | 0.0% | 0 |
| geojson | jq agent | 95.8% | 3766 |
| geojson | jsonrag default | 54.2% | 8129 |
| geojson | jsonrag tuned | 54.2% | 8129 |
| geojson | jsonrag tuned with tools | 70.8% | 17606 |
| geojson | standard default | 50.0% | 8111 |
| geojson | standard tuned | 50.0% | 8142 |
| geojson | whole document | 79.2% | 16183 |
| openapi-large | jq agent | 42.3% | 17259 |
| openapi-large | jsonrag default | 38.5% | 8546 |
| openapi-large | jsonrag tuned | 38.5% | 8546 |
| openapi-large | jsonrag tuned with tools | 57.7% | 24680 |
| openapi-large | standard default | 30.8% | 8294 |
| openapi-large | standard tuned | 32.7% | 8295 |
| openapi-large | whole document | 0.0% | 0 |
| openapi-small | jq agent | 45.7% | 8760 |
| openapi-small | jsonrag default | 56.5% | 8248 |
| openapi-small | jsonrag tuned | 52.2% | 8136 |
| openapi-small | jsonrag tuned with tools | 47.8% | 14910 |
| openapi-small | standard default | 45.7% | 8058 |
| openapi-small | standard tuned | 47.8% | 8061 |
| openapi-small | whole document | 52.2% | 21521 |

## Script grade against judge grade

### On all questions (365 questions)

| format | replies graded | agreed | agreement rate |
|---|---|---|---|
| crd | 738 | 718 | 97.3% |
| cyclonedx | 672 | 657 | 97.8% |
| fhir | 864 | 765 | 88.5% |
| geojson | 728 | 705 | 96.8% |
| openapi-large | 792 | 611 | 77.1% |
| openapi-small | 876 | 683 | 78.0% |

531 replies have grades that differ.

### On run 0's drawn questions (198 questions)

| format | replies graded | agreed | agreement rate |
|---|---|---|---|
| crd | 528 | 510 | 96.6% |
| cyclonedx | 480 | 467 | 97.3% |
| geojson | 560 | 553 | 98.8% |
| openapi-large | 480 | 363 | 75.6% |
| openapi-small | 560 | 449 | 80.2% |

266 replies have grades that differ.

### On questions run 0 never drew (167 questions)

| format | replies graded | agreed | agreement rate |
|---|---|---|---|
| crd | 210 | 208 | 99.0% |
| cyclonedx | 192 | 190 | 99.0% |
| fhir | 864 | 765 | 88.5% |
| geojson | 168 | 152 | 90.5% |
| openapi-large | 312 | 248 | 79.5% |
| openapi-small | 316 | 234 | 74.1% |

265 replies have grades that differ.

## FHIR

32 FHIR patients were left out for documents over 7.5 MB.

The MIMIC-IV on FHIR demo data in this dataset is made available under the Open Data Commons Open Database License (ODbL) v1.0, https://opendatacommons.org/licenses/odbl/1-0/. Source: MIMIC-IV Clinical Database Demo on FHIR version 2.1.0, PhysioNet, https://physionet.org/content/mimic-iv-fhir-demo/.

## Keycloak bonus

Set apart: not part of any headline or table above.

13 of 13 keycloak questions ran; it stopped because every keycloak question in the sample ran.

### On all questions (13 questions)

| right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|
| 7 | 6 | 0 | 0 | 0 | 13 | 53.8% | 53.8% |

### On run 0's drawn questions (8 questions)

| right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|
| 5 | 3 | 0 | 0 | 0 | 8 | 62.5% | 62.5% |

### On questions run 0 never drew (5 questions)

| right | wrong | ran out of window | does not fit the window | refused build | questions | right rate | judge right rate |
|---|---|---|---|---|---|---|---|
| 2 | 3 | 0 | 0 | 0 | 5 | 40.0% | 40.0% |

## Changes after the first data arrived

| when | change | reason |
|---|---|---|
| 2026-12-13, after tuning and check 1, before the first paid call | run 1's spend cap is USD 8.00, not the spec's USD 6.00 | the user's ruling: budgets are per run |
| 2026-12-13, after tuning and check 1, before the first paid call | the query-aware card check was not finished, and the card is off in every column; it stays in the product as an opt-in setting | the user's ruling: skip the check. Unfinished, without FHIR, its block held the answer on 40 of 163 counting and listing questions (24.5%, the bar is 30%) |
| 2026-12-13, after the run, when the report refused a tuning row | 28 rows replaced. Two held-out FHIR questions had never been answered: one id (fhir-written-absent_null-027) had been answered as a tuning question of the same id, another (fhir-written-absent_null-025) twice as one of its two questions. Those 28 rows were left out, and the two questions were answered at the run's commit, by its columns, models and cap, under ids ending in 158f3a39 | the question writer gave different questions the same id, and the run looks a question up by id; ids now name the document and repeated ids are refused (#195) |
| before the first paid call | crd-scripted-0094 dropped | the question names 'openAPIV3Schema.clusterResourceWhitelist.items.kind' and the key points at /spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/clusterResourceWhitelist/items, which is not that field |
| before the first paid call | crd-scripted-0079 dropped | the question names 'openAPIV3Schema.clusterResourceBlacklist.items.kind' and the key points at /spec/versions/0/schema/openAPIV3Schema/properties/spec/properties/clusterResourceBlacklist/items, which is not that field |
| before the first paid call | crd-scripted-0077 dropped | the question names 'openAPIV3Schema.operation.info.items.name' and the key points at /spec/versions/0/schema/openAPIV3Schema/properties/operation/properties/info, which is not that field |
| before the first paid call | crd-scripted-0082 dropped | the question names 'openAPIV3Schema.operation.info.items.value' and the key points at /spec/versions/0/schema/openAPIV3Schema/properties/operation/properties/info, which is not that field |
