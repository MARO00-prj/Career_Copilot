# Database — Career Copilot

Career Copilot stores data in three AWS services (region **us-east-1**):

| Store | What | Key |
|---|---|---|
| **Amazon DynamoDB** table `UserResults` | One item per analysis (the career report) | Partition key `user_id` (Cognito `sub`), sort key `analysis_id` (UUID). GSI `analysis_id-index`. |
| **Amazon S3** bucket (private, SSE) | Uploaded CV files | `cvs/{user sub}/{uuid}.{ext}` |
| **Amazon Cognito** User Pool | User accounts | `sub` |

## `UserResults` item

| Attribute | Type | Description |
|---|---|---|
| `user_id` | S | Cognito user ID from the JWT (never from the request body) |
| `analysis_id` | S | UUID |
| `timestamp` | S | ISO 8601 UTC |
| `job` | M | `title`, `jd_skills` |
| `cv` | M | Parsed skills, languages, years, level, title — **no raw CV text, no contact details** |
| `match` | M | `match_score`, label, `matched_skills`, `skill_gaps` |
| `salary` | M | `salary_min`, `salary_typical`, `salary_max`, currency, period, `inputs_used` |
| `salary_current_profile` | M | Same range for the user's current role |
| `copilot_input` | M | Input reused by the GenAI copilot |

Access patterns: list my history (`Query user_id`), open one report (`GetItem` / GSI), delete one (`DeleteItem`), delete all (`Query` + `DeleteItem`, plus S3 prefix delete).

ER diagram: [`docs/diagrams/erd.png`](../docs/diagrams/erd.png) · full description: section 4.4 of the project documentation.
