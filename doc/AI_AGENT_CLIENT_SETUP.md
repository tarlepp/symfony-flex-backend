# What is this?

<a id="what-is-this"></a>

Client setup, tool-access diagnostics, and PhpStorm MCP details support the
[feature-agent workflow](FEATURE_AGENTS.md).

Profile permissions and approval gates remain in that workflow and its profiles.

## Table of Contents [ᐞ](#table-of-contents)

<a id="table-of-contents"></a>

* [What is this](#what-is-this)
  * [Table of Contents](#table-of-contents)
    * [Client capabilities and hook verification](#client-capabilities-and-hook-verification)
    * [IDE and tool setup](#ide-and-tool-setup)
      * [IDE setup](#ide-setup)
      * [VS Code setup](#vs-code-setup)
      * [JetBrains setup](#jetbrains-setup)
      * [Tool-access diagnostics](#tool-access-diagnostics)
      * [PhpStorm MCP tools](#phpstorm-mcp-tools)

## Client capabilities and hook verification [ᐞ](#table-of-contents)

<a id="client-capabilities-and-hook-verification"></a>

The [AI map][ai-map] distinguishes instructions, profiles, skills, copyable requests,
hooks, and hosted workflows. The [README][ai-inventory] defines the reading order.
Neither a profile nor a hook configuration grants tools, bypasses client policy,
or replaces user approvals.

The [hook contract][h] initially targets Copilot CLI and the VS Code Copilot session
target on Unix-like hosts. Inspect `.github/hooks/*.json` in the revision being
used: the contract is not evidence that a particular hook is installed. Other
harnesses can use different payloads and discovery rules. Copilot CLI running in
a JetBrains terminal does not establish that the JetBrains Copilot plugin loads
repository hooks. Cloud agent and Windows are outside the initial target.

Before relying on a hook or agent workflow, use a separately authorized,
non-production scenario in each intended client and harness. Record the client
and version, repository revision, scenario, result, and any unverified paths
using the [compatibility evidence guide](FEATURE_AGENTS.md#recording-compatibility-evidence).
Do not include credentials or private task data. A static metadata check does
not prove live discovery, enforcement, tool access, or delegation; a passing
scenario does not establish support in another client.

## IDE and tool setup [ᐞ](#table-of-contents)

<a id="ide-and-tool-setup"></a>

### IDE setup [ᐞ](#table-of-contents)

<a id="ide-setup"></a>

Configure tools in the IDE running Copilot, not the PHP container. Profile
allowlists cannot install an MCP server, authenticate it, or enable tools
disabled by the user or organization. Use an account with access to the target
repository and the minimum necessary read permissions. Keep credentials in the
client's secure authentication configuration, never in repository files.

The profiles already permit GitHub reads; permission entries alone do not
connect the IDE to GitHub. Use the following configuration in the client
location described below. This is an IDE-host configuration, not a container
command or agent `mcp-servers` entry. Merge the `github` server into an existing
`servers` object without replacing other servers. If GitHub tools already work,
reuse that connection rather than adding a duplicate.

```json
{
  "servers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/readonly"
    }
  }
}
```

The official [remote server reference][github-mcp-remote] documents the `/readonly`
endpoint. It exposes only read operations and uses client-managed OAuth, without
a token in this example. The explicit profile allowlists still limit which of
those tools each agent may use. Authenticate with an account that can access the
linked repository; IDE sign-in alone does not prove MCP authentication. Do not
commit client credentials or paste tokens into chat.

### VS Code setup [ᐞ](#table-of-contents)

<a id="vs-code-setup"></a>

Open this repository on the IDE host and use **MCP: Add Server** to add the HTTP
server above with ID `github`, choosing your user configuration. For a
deliberately shared workspace connection, use `.vscode/mcp.json` at the
repository root instead. Configure a server in only one location. The [official
setup guide][github-mcp-setup] also provides registry installation; check its
resulting server ID against the profile references.

Use **MCP: List Servers** to select and start `github`, accept the trust prompt,
and complete OAuth authentication. In the Local harness, enable
`pull_request_read`, `issue_read`, `get_file_contents`, and `get_commit` in
Chat's **Configure Tools** picker. In the Copilot harness, use **Chat: Open
Customizations** and the **Tools** tab. Keep the native web-fetch tool enabled
for non-GitHub documentation URLs.

Reload the agent profiles and start a fresh `feature-lead` conversation. Inspect
tools in the same harness used for the failing session: successful retrieval in
another harness does not establish this session's access.

### JetBrains setup [ᐞ](#table-of-contents)

<a id="jetbrains-setup"></a>

On the IDE host, update the GitHub Copilot plugin, sign in, and open Copilot
Chat's **Agent** tab. Click **Configure your MCP server**, then **Add MCP
Tools** to open Copilot's `mcp.json`. Merge the configuration above into that
file; use the location opened by the plugin rather than guessing an `.idea`
path. These steps follow the [official setup guide][github-mcp-setup] and [IDE
MCP instructions][ide-mcp].

Accept the MCP authentication prompt and complete the browser OAuth flow.
Reconnect the server if required, then enable `pull_request_read`, `issue_read`,
`get_file_contents`, and `get_commit` in the Copilot tool picker. Keep the
native `web_fetch` tool enabled for non-GitHub documentation URLs. Reload
profiles or start a fresh `feature-lead` conversation after changing tool
exposure.

Copilot's MCP connection is separate from PhpStorm's built-in IDE MCP server.
Enabling the latter alone cannot fetch GitHub reviews. Organization policy or
OAuth app restrictions may require administrator approval; adding profile
entries cannot override those restrictions.

### Tool-access diagnostics [ᐞ](#table-of-contents)

<a id="tool-access-diagnostics"></a>

The allowlists include `web`, VS Code's canonical `web/fetch`, the observed
JetBrains `web_fetch` tool, and `github/<tool>` / `github-mcp-server/<tool>` MCP
references. They also include the flattened `github-<tool>` /
`github-mcp-server-<tool>` names exposed in this JetBrains environment. These
are compatibility entries, not guarantees that every client exposes all of them.
The named GitHub tools are `pull_request_read`, `issue_read`,
`get_file_contents`, and `get_commit`; no GitHub wildcard is enabled. If a
configured server uses a different name, inspect its discovered canonical tool
references and update the explicit allowlists rather than enabling all tools.
Unavailable names are ignored. Agent-level `mcp-servers` frontmatter is not an
IDE setup mechanism.

Keep `tools` in a single-line YAML flow array (`tools: ['read', 'search']`).
JetBrains has reported block-list entries as literal tool names, for example
`Unknown tool: '- get_terminal_output'`. This diagnostic suggests a frontmatter
parsing issue, not that the tool name should include a leading dash. Restore the
flow-array format and reload the profile before diagnosing tool availability.
Valid YAML alone does not prove client parser compatibility.

Before delivery, use this read-only diagnostic request in each IDE, replacing
the placeholder with a review URL you can access:

```text
Read <GitHub review URL> without editing files or changing GitHub state.
Inspect your available tools and report the exact GitHub read and web-fetch
tool names. Use pull_request_read with get_reviews and get_review_comments
to retrieve the linked review body and inline threads, following pagination.
Include relevant replies, comment identifiers, paths, and current/original
line anchors. Do not substitute the PR description for review comments.
If retrieval fails, report the exact tool, method, target, and observed error.
Distinguish a missing tool from authentication or repository-access failure.
Preserve partial evidence and identify only the remaining gaps.
Do not start implementation or delegate a delivery task.
```

Confirm that the tool calls actually retrieve the linked review and inline
comments, not just the PR description. Check specialist access separately during
an authorized delivery; a successful lead fetch does not prove that subagents
inherit the same tools. If tools are missing or return authorization errors,
check the picker, MCP connection/logs, sign-in, repository permissions, and
organization MCP policy before retrying. Do not request tokens in chat.

Apply the matching diagnostic on the IDE host:

* **No GitHub tools in the normal Agent picker:** start/reconnect MCP, complete
  OAuth, enable the four read tools, and check organization policy.
* **Normal Agent can read; custom agent cannot:** compare discovered canonical
  tool names with that profile's `tools` entries, reload it, and retry in a
  fresh session.
* **Lead can read; specialist cannot:** inspect the specialist's actual
  inventory and inherited tool exposure during authorized delivery; forward
  retrieved evidence through the existing caller.
* **Authentication or permission errors:** reauthenticate MCP and check target
  repository access and organization OAuth restrictions. Do not enable write
  tools.
* **PR body loads but inline comments are missing:** retrieve both review
  methods and all pages/cursors. An HTML fetch is not proof of complete review
  access.

An access blocker must carry the diagnostic evidence above, not just "I couldn't
access GitHub." If no applicable tool is exposed, report that inventory gap
without inventing an attempted call. Do not infer that the user declined to
provide comments unless their actual response says so. Forward successfully
retrieved context even when another part remains inaccessible. Only the lead
asks for setup changes or genuinely missing pasted context; specialists return
the specific gap through their caller.

### PhpStorm MCP tools [ᐞ](#table-of-contents)

<a id="phpstorm-mcp-tools"></a>

PhpStorm's [built-in MCP server][phpstorm-mcp] exposes IDE/project operations to
connected clients. It is separate from the GitHub MCP server and Copilot's
native tools: enabling it does not provide GitHub reviews, web fetching,
questions, or subagent delegation. Native entries such as `get_errors`,
`list_dir`, and `run_in_terminal` are not PhpStorm MCP tool identifiers. They
remain compatibility entries for clients that expose them, not aliases for
similarly named IDE MCP tools.

The profiles use the current documented tool names with a `jetbrains/`
namespace. Configure the IDE MCP connection with server name `jetbrains`, or
replace that prefix with the actual canonical references discovered by the
client. Do not infer the installed tool inventory from current online docs:
availability varies with the IDE/plugin version and exposed-tool settings. These
entries have not been verified against a connected local IDE server.

| Allowed roles | PhpStorm MCP tools |
| --- | --- |
| Four delivery roles | `list_directory_tree`, `read_file` |
| Four delivery roles | `search_file`, `search_text`, `search_regex` |
| Four delivery roles | `search_symbol` |
| Four delivery roles | `get_symbol_info`, `analyze_calls` |
| Four delivery roles | `get_composer_dependencies`, `get_php_project_config` |
| Four delivery roles | `git_status` |
| Implementer and verifier | `get_file_problems`, `lint_files` |
| Implementer and verifier | `execute_terminal_command` |
| Implementer only | `apply_patch`, `create_new_file`, `rename_refactoring` |
| Conflict resolver | `list_directory_tree`, `read_file` |
| Conflict resolver | `search_file`, `search_text`, `search_regex` |
| Conflict resolver | `search_symbol`, `get_symbol_info`, `analyze_calls` |
| Conflict resolver | `git_status`, `get_file_problems`, `lint_files` |
| Conflict resolver | `execute_terminal_command`, `apply_patch` |
| CVE fixer | `list_directory_tree`, `read_file` |
| CVE fixer | `search_file`, `search_text`, `search_regex`, `search_symbol` |
| CVE fixer | `get_symbol_info`, `analyze_calls` |
| CVE fixer | `get_composer_dependencies`, `get_php_project_config` |
| CVE fixer | `git_status`, `get_file_problems`, `lint_files` |
| CVE fixer | `execute_terminal_command`, `apply_patch` |
| Bug reproducer and reviewers | `list_directory_tree`, `read_file` |
| Bug reproducer and reviewers | `search_file`, `search_text`, `search_regex` |
| Bug reproducer and reviewers | `git_status`, `execute_terminal_command` |

The lead and architect have no terminal execution entries. The verifier may
execute only scoped, non-fixing validation; it has no IDE mutation entries. The
implementer may mutate only under the existing approved delivery or repair
contract; the conflict resolver has only its approved rebase scope, and the CVE
fixer only its approved remediation scope. No role has `jetbrains/*`, universal
`execute_tool`, arbitrary IDE action invocation, database execution, or
quick-fix access. Router-only exposure is not supported by these explicit lists:
expose the permitted tools directly instead of enabling a router that can reach
unlisted operations.

The bug reproducer may run only scoped non-production diagnostics. The two
reviewers may run read-only inspection commands, not tests or fixers. Terminal
access is broader than these instructions and is not an isolation boundary.

To connect from the IDE/client host:

1. In PhpStorm Settings, find **MCP Server**, enable the bundled plugin and
   server, and review the access confirmation. Keep command confirmation
   enabled; do not enable brave mode for this workflow.
2. Use **Auto-Configure** for the intended client or copy its generated manual
   connection configuration into that client's MCP settings. Use the actual
   generated endpoint/transport; do not hardcode a port or commit machine-local
   paths or connection secrets. Connecting Copilot inside PhpStorm uses
   Copilot's MCP configuration, not just enabling the IDE server.
3. In **MCP Server → Exposed Tools**, enable the role-appropriate tools above
   for direct exposure. Check the client tool picker for their actual names,
   then restart/reconnect the client and reload the profiles.

Use this non-mutating smoke request in the connected client:

```text
Use the jetbrains MCP server to list this project's root directory, read
composer.json, and find the App\Kernel symbol. Supply the current repository
root as projectPath where supported. Do not edit files, run commands, or
delegate. Report the exact tool names used and any unavailable tools.
```

For code navigation, prefer `search_symbol`, `get_symbol_info`, and
`analyze_calls` over text search when available. Scope reads and searches to
this repository, provide `projectPath` where supported, and treat IDE inspection
results as supplemental evidence, not replacements for required repository
checks. Truncated or incomplete inspection output is not a passing check.
`execute_terminal_command` runs in the IDE environment, not automatically in the
PHP container: use the existing host-safe Make targets or explicit
`docker compose exec -T php` commands from the repository root.

[ai-map]: AI_AGENTS_AND_SKILLS.md#ai-development-map
[ai-inventory]: ../README.md#ai-assisted-development
[h]: AI_RULES.md#repository-hook-contract
[github-mcp-setup]: https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/set-up-the-github-mcp-server
[github-mcp-remote]: https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md
[ide-mcp]: https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp/extend-copilot-chat-with-mcp
[phpstorm-mcp]: https://www.jetbrains.com/help/phpstorm/mcp-server.html

---

[Back to feature-agent workflow](FEATURE_AGENTS.md)
