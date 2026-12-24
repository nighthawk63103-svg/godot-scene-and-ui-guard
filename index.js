// godot-scene-and-ui-guard - DSH plugin package entry.
// Skills, slash commands and the MCP server are declared in plugin.json at the
// package root (relative ${PLUGIN_ROOT} paths); this module only needs to
// load as the package entry point. Zero external dependencies: built-in Node.js only.

/** No-op apply: the guard carries no Host JavaScript plugin of its own. */
export function apply(ctx, config) {
  return () => {};
}
