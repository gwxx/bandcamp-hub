# 04: Complete ISO Week Date Range Layout

**What to build:** Ensure start and end dates for every **ISO Week** display completely without ellipsis truncation in both the left `ISO WEEKS` sidebar and main-content week headers—by converting each left-sidebar week item to a clean two-line stacked layout while preserving the slim `240px` sidebar width, and adding responsive wrapping protection to main-content **ISO Week** header bars.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The left desktop `ISO WEEKS` sidebar retains its compact `240px` width so horizontal room for **Release Card View** and **Release List View** is preserved.
- [x] Each left-sidebar **ISO Week** item removes single-line truncation and stacks two lines cleanly on the left: Line 1 shows the bold `YYYY-Www` week code, Line 2 shows the complete non-wrapping `MM/DD ~ MM/DD` start-to-end date range (including cross-year spans such as `12/29 ~ 01/04`), and the row tooltip provides the full year-qualified date range (`YYYY-Www (YYYY-MM-DD ~ YYYY-MM-DD)`).
- [x] The right-aligned `unlistened/total` count badge remains vertically centered and non-shrinking so even 3-digit counts (for example `100/120`) never compress or clip the second-line date range.
- [x] Main-content **ISO Week** header bars enable flex wrapping with consistent spacing gaps and keep full date ranges (`YYYY-MM-DD ~ YYYY-MM-DD`) non-breaking internally so narrower viewports or **Release List View**'s "全部展開／收合" toggle wrap gracefully without clipping or splitting dates mid-range.
- [x] Full-stack interactive harness tests verify non-truncated two-line sidebar week date rendering (including cross-year ranges and 3-digit counts), full-year tooltips, preserved compact sidebar width, and responsive main-content header wrapping structure.
