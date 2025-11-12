// Tool name to display message mapping
const TOOL_MESSAGES: Record<string, string> = {
  // Web search
  'search_web': 'Searching the web',
  
  // Desktop Commander - Filesystem
  'read_file': 'Reading file',
  'write_file': 'Writing file',
  'create_directory': 'Creating directory',
  'list_directory': 'Listing directory',
  'edit_block': 'Editing file',
  'read_multiple_files': 'Reading files',
  'move_file': 'Moving file',
  
  // Desktop Commander - Process
  'start_process': 'Running command',
  'interact_with_process': 'Executing command',
  'read_process_output': 'Reading output',
  
  // Desktop Commander - Search
  'start_search': 'Searching files',
  'get_more_search_results': 'Fetching results',
  
  // GitHub MCP
  'search_repositories': 'Searching GitHub repositories',
  'search_code': 'Searching GitHub code',
  'search_users': 'Searching GitHub users',
  'search_issues': 'Searching GitHub issues',
  'get_file_contents': 'Fetching file from GitHub',
  'create_repository': 'Creating repository',
  'create_issue': 'Creating issue',
  'create_pull_request': 'Creating pull request',
  'list_pull_requests': 'Listing pull requests',
  'fork_repository': 'Forking repository',
  'create_branch': 'Creating branch',
  'push_files': 'Pushing files to GitHub',
  
  // Fallback
  'default': 'Processing'
};

export function getToolMessage(toolName: string, query?: string): string {
  const baseMessage = TOOL_MESSAGES[toolName] || TOOL_MESSAGES['default'];
  
  // For search operations, optionally append query preview
  const isSearchTool = toolName.includes('search') || toolName === 'search_web';
  
  if (query && isSearchTool) {
    const queryPreview = query.length > 40 ? query.substring(0, 40) + '...' : query;
    return `${baseMessage}: "${queryPreview}"`;
  }
  
  return `${baseMessage}...`;
}

