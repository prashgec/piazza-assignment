# Requirement-to-test matrix

Run every test with `python -m pytest`. Unit tests have marker `unit` and live
in `tests/test_rules.py`; API tests have marker `api` in `tests/test_api.py`.
Fixture registrations/logins are asserted before the scenario proceeds.

## Required scenario

Every row below is checked by
`tests/test_api.py::test_tc01_tc20_required_piazza_scenario`, whose comments
identify the corresponding assertions. The integrated sequence checks state
across operations; independent tests below isolate failures and boundaries.

| ID | Assertion |
| --- | --- |
| TC01 | Four successful registrations; four distinct user IDs |
| TC02 | Four successful logins; bearer tokens issued and used |
| TC03 | Unauthenticated browse returns 401 |
| TC04 | Olga creates Tech post with future expiry (201) |
| TC05 | Nick creates Tech post (201) |
| TC06 | Mary creates Tech post (201) |
| TC07 | Browse yields exactly those three with zero counts/no comments |
| TC08 | Nick and Olga like Mary's post (200 each) |
| TC09 | Nestor likes Nick's post, dislikes Mary's (200 each) |
| TC10 | Mary has two likes/one dislike; Nick one like |
| TC11 | Mary's own like returns 403 |
| TC12 | Nick and Olga each add two comments (201 each) |
| TC13 | Browsing preserves counts and all four comment bodies |
| TC14 | Nestor creates Health post (201) |
| TC15 | Health browse contains exactly that post |
| TC16 | Mary adds Health comment; recorded author checked |
| TC17 | Mary's Health reaction at expiry returns 409 |
| TC18 | Health post stays readable/Expired with existing comment |
| TC19 | Expired Sport browse returns empty list |
| TC20 | Mary's live Tech post ranks first by three reactions |

## Additional API coverage

All names in this section are prefixed `tests/test_api.py::`.

| Requirement | Test name(s) |
| --- | --- |
| Hash storage, public fields, case-insensitive duplicate | `test_registration_hashes_password_and_never_exposes_credentials` |
| Incorrect/unknown login | `test_incorrect_login` |
| All six business operations protected | `test_all_business_endpoints_require_valid_bearer` |
| Invalid, expired, missing exp, wrong algorithm/signature, unknown subject | `test_invalid_and_expired_tokens` |
| Issued token lifetime and exact expiry | `test_login_tokens_expire_at_configured_boundary` |
| Blank text, topics, expiry, forbidden supplied identity/timestamps | `test_invalid_post_inputs_are_422_and_leave_database_unchanged` |
| Exact topic/status spellings | `test_invalid_filters_and_topics` |
| Invalid registration/login input | `test_invalid_credentials_are_422` |
| Server identity/time, offset normalisation, multiple/deduplicated topics | `test_server_author_timestamps_and_timezone_normalisation` |
| Repeated/switched reactions, one persisted row | `test_repeated_and_switched_reactions_keep_one_row` |
| Invalid reaction values or forged author | `test_invalid_reaction` |
| Empty comments/forged author leave DB unchanged | `test_invalid_comment` |
| Author's repeated comments, timestamps | `test_author_can_comment_multiple_times_on_own_live_post` |
| Missing resources before mutation | `test_missing_post_is_404` |
| Before/exactly at/after expiry; both interactions/retries; history; 409 before 403 | `test_expiry_boundary_blocks_both_interactions_and_keeps_history` |
| Live/Expired/omitted/empty filters | `test_filters_return_live_expired_or_both` |
| Ranking zero score, timestamp/ID ties, expired high score, comments excluded | `test_ranking_zero_reactions_ties_and_expired_high_score` |
| Empty topic/no live ranking | `test_empty_ranking_and_browsing` |
| Users/post/topics/reaction/comments and token survive reopening same DB | `test_data_survives_closing_and_reopening_application` |
| Public health, docs and OpenAPI contract/security | `test_public_health_and_generated_api_documentation` |

## Direct unit coverage

All names are prefixed `tests/test_rules.py::`.

| Requirement | Test name(s) |
| --- | --- |
| Microsecond expiry boundaries | `test_expiry_exact_boundary` |
| Equivalent timezone instants | `test_expiry_compares_equivalent_timezones` |
| Like/dislike counts including empty input | `test_reaction_count_rule` |
| Both reaction kinds, comments excluded | `test_ranking_counts_both_reaction_types_and_ignores_comments` |
| Newest creation wins tie | `test_ranking_tie_uses_newest_creation` |
| Lowest integer ID wins exact tie | `test_ranking_exact_tie_uses_lowest_integer_identifier` |
| Expired high-score exclusion | `test_ranking_excludes_expired_posts_even_with_more_reactions` |
| Empty/all-expired ranking | `test_ranking_returns_empty_without_live_posts` |
| Salted Argon2 hashing and verification | `test_password_hash_is_salted_and_verifies_only_correct_password` |
| JWT expiry immediately before/at/after | `test_token_expiry_boundary` |
| Malformed/immature signed claims | `test_invalid_signed_token_claims` |
| Large JSON integer robustness | `test_large_numeric_expiry_cannot_crash_token_validation` |
| Required secret, positive token lifetime, SQLite config | `test_configuration_rejects_invalid_values` |

## Isolation and interpretation

Each API test has its own pytest `tmp_path` database, SQLAlchemy engine,
application lifespan and fixed UTC clock. No development database is opened.
Tests create real Argon2 hashes and signed JWTs, not authentication bypasses.
Time advances directly through the clock fixture, with no sleep or network.
Persistence uses two separate app/engine lifespans against the same temporary
file, keeping the signing secret consistent.
