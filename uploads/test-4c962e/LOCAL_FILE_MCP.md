# Local File MCP — Overview

## Purpose

This project is a small local Model Context Protocol (MCP) server. It runs as a child process and communicates with an MCP host over standard input and output (stdio). It provides three tools for working with UTF-8 text files.

## Tools

- **`file_read`** reads a text file and returns its contents.
- **`file_write`** creates a text file. It refuses to replace an existing file unless the caller sets `overwrite` to `true`.
- **`file_edit`** replaces one exact text snippet. The snippet must occur exactly once; missing or repeated matches return an error without editing the file.

## File access scope

Each tool accepts a relative path under `FILE_MCP_ROOT`. The server rejects absolute paths, paths that escape the root, and symlinks that resolve outside it. `FILE_MCP_ROOT` defaults to the process working directory, so configure it explicitly in the MCP host to choose the directory the tools can access.

## Setup

1. Use Node.js 20 or newer.
2. Open a terminal in this project directory and run `npm install`.
3. Add the server to your MCP host configuration with `command` set to `node`, `args` pointing to `server.mjs`, and `FILE_MCP_ROOT` set to the directory you want to expose.

The server uses stdout for MCP protocol messages and sends its startup notice to stderr.
