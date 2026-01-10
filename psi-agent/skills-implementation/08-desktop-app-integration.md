# Ticket 08: Desktop App Integration

## Summary

Create the frontend components in the Margot desktop app for managing skills. This enables Patrick to view, edit, and create skills directly from the UI without touching files.

## Problem

Skills are powerful but need a user-friendly interface for:
1. Viewing available skills and their descriptions
2. Editing skill content for surgical modifications
3. Creating new skills from templates
4. Refreshing after changes

## Solution

Create React components in the Tauri frontend:
- `SkillsPanel` — List of available skills with actions
- `SkillEditor` — Monaco editor for skill content
- `SkillCreateDialog` — Form for creating new skills

## Implementation

### File: `src/components/settings/SkillsPanel.tsx`

```tsx
/**
 * Skills Management Panel
 * 
 * Displays available skills and provides management actions.
 */

import React, { useState, useEffect, useCallback } from 'react';
import { 
  List, 
  ListItem, 
  ListItemText, 
  ListItemSecondaryAction,
  IconButton,
  Typography,
  Paper,
  Button,
  Chip,
  Box,
  Tooltip,
  CircularProgress,
  Alert
} from '@mui/material';
import {
  Edit as EditIcon,
  Delete as DeleteIcon,
  Refresh as RefreshIcon,
  Add as AddIcon,
  Code as CodeIcon,
  Description as DescriptionIcon
} from '@mui/icons-material';

import { SkillEditor } from './SkillEditor';
import { SkillCreateDialog } from './SkillCreateDialog';
import { skillsApi, SkillSummary } from '../../api/skills';


interface SkillsPanelProps {
  onSkillsChange?: () => void;
}


export const SkillsPanel: React.FC<SkillsPanelProps> = ({ onSkillsChange }) => {
  const [skills, setSkills] = useState<SkillSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editingSkill, setEditingSkill] = useState<string | null>(null);
  const [createDialogOpen, setCreateDialogOpen] = useState(false);

  const loadSkills = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await skillsApi.listSkills();
      setSkills(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load skills');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSkills();
  }, [loadSkills]);

  const handleRefresh = async () => {
    try {
      await skillsApi.refreshSkills();
      await loadSkills();
      onSkillsChange?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to refresh skills');
    }
  };

  const handleDelete = async (skillName: string) => {
    if (!window.confirm(`Delete skill "${skillName}"? This cannot be undone.`)) {
      return;
    }
    
    try {
      await skillsApi.deleteSkill(skillName);
      await loadSkills();
      onSkillsChange?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete skill');
    }
  };

  const handleEditorClose = async () => {
    setEditingSkill(null);
    await loadSkills();
    onSkillsChange?.();
  };

  const handleCreateComplete = async () => {
    setCreateDialogOpen(false);
    await loadSkills();
    onSkillsChange?.();
  };

  if (editingSkill) {
    return (
      <SkillEditor 
        skillName={editingSkill} 
        onClose={handleEditorClose}
      />
    );
  }

  return (
    <Paper sx={{ p: 2 }}>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={2}>
        <Typography variant="h6">
          Agent Skills
        </Typography>
        <Box>
          <Tooltip title="Create new skill">
            <IconButton onClick={() => setCreateDialogOpen(true)} color="primary">
              <AddIcon />
            </IconButton>
          </Tooltip>
          <Tooltip title="Refresh skills">
            <IconButton onClick={handleRefresh} disabled={loading}>
              <RefreshIcon />
            </IconButton>
          </Tooltip>
        </Box>
      </Box>

      <Typography variant="body2" color="textSecondary" paragraph>
        Skills are modular instruction packages that extend the coordinator's capabilities.
        Edit skills to make surgical changes to agent behavior without code modifications.
      </Typography>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box display="flex" justifyContent="center" p={4}>
          <CircularProgress />
        </Box>
      ) : skills.length === 0 ? (
        <Alert severity="info">
          No skills found. Create a new skill to get started.
        </Alert>
      ) : (
        <List>
          {skills.map((skill) => (
            <ListItem 
              key={skill.name}
              divider
              sx={{ 
                '&:hover': { bgcolor: 'action.hover' },
                borderRadius: 1,
                mb: 0.5
              }}
            >
              <ListItemText
                primary={
                  <Box display="flex" alignItems="center" gap={1}>
                    <Typography variant="subtitle1" fontWeight="medium">
                      {skill.name}
                    </Typography>
                    {skill.has_scripts && (
                      <Tooltip title="Has scripts">
                        <CodeIcon fontSize="small" color="action" />
                      </Tooltip>
                    )}
                    {skill.has_references && (
                      <Tooltip title="Has references">
                        <DescriptionIcon fontSize="small" color="action" />
                      </Tooltip>
                    )}
                  </Box>
                }
                secondary={
                  <Typography 
                    variant="body2" 
                    color="textSecondary"
                    sx={{ 
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      maxWidth: '500px'
                    }}
                  >
                    {skill.description}
                  </Typography>
                }
              />
              <ListItemSecondaryAction>
                <Tooltip title="Edit skill">
                  <IconButton 
                    edge="end" 
                    onClick={() => setEditingSkill(skill.name)}
                    sx={{ mr: 1 }}
                  >
                    <EditIcon />
                  </IconButton>
                </Tooltip>
                <Tooltip title="Delete skill">
                  <IconButton 
                    edge="end" 
                    onClick={() => handleDelete(skill.name)}
                    color="error"
                  >
                    <DeleteIcon />
                  </IconButton>
                </Tooltip>
              </ListItemSecondaryAction>
            </ListItem>
          ))}
        </List>
      )}

      <SkillCreateDialog
        open={createDialogOpen}
        onClose={() => setCreateDialogOpen(false)}
        onComplete={handleCreateComplete}
      />
    </Paper>
  );
};
```

### File: `src/components/settings/SkillEditor.tsx`

```tsx
/**
 * Skill Editor Component
 * 
 * Monaco-based editor for editing SKILL.md content.
 */

import React, { useState, useEffect, useCallback } from 'react';
import Editor from '@monaco-editor/react';
import {
  Box,
  Paper,
  Typography,
  Button,
  IconButton,
  Alert,
  CircularProgress,
  Divider
} from '@mui/material';
import {
  Save as SaveIcon,
  Close as CloseIcon,
  Undo as UndoIcon
} from '@mui/icons-material';

import { skillsApi } from '../../api/skills';


interface SkillEditorProps {
  skillName: string;
  onClose: () => void;
}


export const SkillEditor: React.FC<SkillEditorProps> = ({ 
  skillName, 
  onClose 
}) => {
  const [content, setContent] = useState<string>('');
  const [originalContent, setOriginalContent] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadContent = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await skillsApi.getSkillRaw(skillName);
      setContent(data.content);
      setOriginalContent(data.content);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load skill');
    } finally {
      setLoading(false);
    }
  }, [skillName]);

  useEffect(() => {
    loadContent();
  }, [loadContent]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    setSuccess(null);
    
    try {
      await skillsApi.updateSkill(skillName, content);
      setOriginalContent(content);
      setSuccess('Skill saved successfully');
      setTimeout(() => setSuccess(null), 3000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save skill');
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => {
    setContent(originalContent);
    setError(null);
    setSuccess(null);
  };

  const hasChanges = content !== originalContent;

  return (
    <Paper sx={{ p: 2, height: '100%', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={2}>
        <Box display="flex" alignItems="center" gap={2}>
          <Typography variant="h6">
            Edit: {skillName}
          </Typography>
          {hasChanges && (
            <Typography variant="caption" color="warning.main">
              (unsaved changes)
            </Typography>
          )}
        </Box>
        <Box display="flex" gap={1}>
          <Button
            variant="outlined"
            startIcon={<UndoIcon />}
            onClick={handleReset}
            disabled={!hasChanges || saving}
          >
            Reset
          </Button>
          <Button
            variant="contained"
            startIcon={saving ? <CircularProgress size={20} /> : <SaveIcon />}
            onClick={handleSave}
            disabled={!hasChanges || saving}
          >
            Save
          </Button>
          <IconButton onClick={onClose}>
            <CloseIcon />
          </IconButton>
        </Box>
      </Box>

      <Divider sx={{ mb: 2 }} />

      {/* Alerts */}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}
      {success && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setSuccess(null)}>
          {success}
        </Alert>
      )}

      {/* Editor */}
      <Box flex={1} border={1} borderColor="divider" borderRadius={1} overflow="hidden">
        {loading ? (
          <Box display="flex" justifyContent="center" alignItems="center" height="100%">
            <CircularProgress />
          </Box>
        ) : (
          <Editor
            height="100%"
            defaultLanguage="markdown"
            value={content}
            onChange={(value) => setContent(value || '')}
            theme="vs-dark"
            options={{
              minimap: { enabled: false },
              wordWrap: 'on',
              lineNumbers: 'on',
              fontSize: 14,
              scrollBeyondLastLine: false,
              automaticLayout: true
            }}
          />
        )}
      </Box>

      {/* Footer hints */}
      <Box mt={2}>
        <Typography variant="caption" color="textSecondary">
          SKILL.md format: YAML frontmatter (name, description) followed by markdown instructions.
          The frontmatter name must match "{skillName}".
        </Typography>
      </Box>
    </Paper>
  );
};
```

### File: `src/components/settings/SkillCreateDialog.tsx`

```tsx
/**
 * Create Skill Dialog
 * 
 * Form for creating new skills.
 */

import React, { useState } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  TextField,
  Button,
  Alert,
  CircularProgress
} from '@mui/material';

import { skillsApi } from '../../api/skills';


interface SkillCreateDialogProps {
  open: boolean;
  onClose: () => void;
  onComplete: () => void;
}


export const SkillCreateDialog: React.FC<SkillCreateDialogProps> = ({
  open,
  onClose,
  onComplete
}) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async () => {
    // Validate name format
    if (!/^[a-z][a-z0-9-]*$/.test(name)) {
      setError('Name must be lowercase with hyphens (e.g., my-skill)');
      return;
    }

    if (description.length > 1024) {
      setError('Description must be 1024 characters or less');
      return;
    }

    setCreating(true);
    setError(null);

    try {
      await skillsApi.createSkill(name, description);
      setName('');
      setDescription('');
      onComplete();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create skill');
    } finally {
      setCreating(false);
    }
  };

  const handleClose = () => {
    setName('');
    setDescription('');
    setError(null);
    onClose();
  };

  return (
    <Dialog open={open} onClose={handleClose} maxWidth="sm" fullWidth>
      <DialogTitle>Create New Skill</DialogTitle>
      <DialogContent>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        <TextField
          autoFocus
          margin="dense"
          label="Skill Name"
          fullWidth
          value={name}
          onChange={(e) => setName(e.target.value)}
          helperText="Lowercase with hyphens (e.g., my-new-skill)"
          disabled={creating}
        />

        <TextField
          margin="dense"
          label="Description"
          fullWidth
          multiline
          rows={3}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          helperText={`${description.length}/1024 - Describes when this skill should be used`}
          disabled={creating}
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={handleClose} disabled={creating}>
          Cancel
        </Button>
        <Button 
          onClick={handleCreate} 
          variant="contained"
          disabled={!name || !description || creating}
          startIcon={creating ? <CircularProgress size={20} /> : null}
        >
          Create
        </Button>
      </DialogActions>
    </Dialog>
  );
};
```

### File: `src/api/skills.ts`

```typescript
/**
 * Skills API Client
 * 
 * Functions for interacting with the skills API endpoints.
 */

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';


export interface SkillSummary {
  name: string;
  description: string;
  path: string;
  last_modified: string | null;
  has_scripts: boolean;
  has_references: boolean;
}


export interface SkillDetail extends SkillSummary {
  content: string;
  scripts: Record<string, string>;
  references: Record<string, string>;
}


async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  return response.json();
}


export const skillsApi = {
  async listSkills(): Promise<SkillSummary[]> {
    const response = await fetch(`${API_BASE}/skills`);
    return handleResponse(response);
  },

  async getSkill(name: string, includeResources = false): Promise<SkillDetail> {
    const url = `${API_BASE}/skills/${name}?include_resources=${includeResources}`;
    const response = await fetch(url);
    return handleResponse(response);
  },

  async getSkillRaw(name: string): Promise<{ content: string }> {
    const response = await fetch(`${API_BASE}/skills/${name}/raw`);
    return handleResponse(response);
  },

  async updateSkill(name: string, content: string): Promise<void> {
    const response = await fetch(`${API_BASE}/skills/${name}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content })
    });
    return handleResponse(response);
  },

  async createSkill(name: string, description: string, content = ''): Promise<void> {
    const response = await fetch(`${API_BASE}/skills`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description, content })
    });
    return handleResponse(response);
  },

  async deleteSkill(name: string): Promise<void> {
    const response = await fetch(`${API_BASE}/skills/${name}`, {
      method: 'DELETE'
    });
    return handleResponse(response);
  },

  async refreshSkills(): Promise<{ skills_count: number; skill_names: string[] }> {
    const response = await fetch(`${API_BASE}/skills/refresh`, {
      method: 'POST'
    });
    return handleResponse(response);
  }
};
```

## Integration with Settings Page

```tsx
// In src/pages/Settings.tsx or similar
import { SkillsPanel } from '../components/settings/SkillsPanel';

export const SettingsPage: React.FC = () => {
  return (
    <Box>
      {/* Other settings sections */}
      
      <SkillsPanel 
        onSkillsChange={() => {
          // Optionally refresh coordinator system prompt
          // or notify other components
        }}
      />
    </Box>
  );
};
```

## Testing

### Manual Testing Checklist

1. **List Skills**: Verify all skills display with correct info
2. **Edit Skill**: 
   - Open editor for a skill
   - Make changes
   - Save and verify persistence
   - Reset and verify original content restored
3. **Create Skill**:
   - Open create dialog
   - Enter valid name/description
   - Verify skill created and appears in list
4. **Delete Skill**:
   - Delete a test skill
   - Confirm it's removed from list
5. **Refresh**:
   - Manually add a skill file
   - Click refresh
   - Verify new skill appears

## Acceptance Criteria

- [ ] `SkillsPanel` displays all discovered skills
- [ ] `SkillEditor` loads and saves skill content via Monaco
- [ ] `SkillCreateDialog` creates new skills with validation
- [ ] Delete confirmation prevents accidental deletion
- [ ] Refresh button triggers skill rediscovery
- [ ] Error states handled gracefully
- [ ] Unsaved changes indicator in editor
- [ ] Loading states for all async operations

## Dependencies

- Ticket 07: Skills API Endpoints
- Monaco Editor package: `@monaco-editor/react`

## Estimated Effort

3 hours
