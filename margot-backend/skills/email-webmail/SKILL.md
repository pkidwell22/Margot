---
name: email-webmail
description: Web-based email interaction patterns for Gmail, Outlook, Yahoo Mail, and other webmail clients
homepage:
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - send email
  - compose email
  - check email
  - read email
  - reply to email
  - open gmail
  - open outlook
  - write email
domains:
  - mail.google.com
  - outlook.live.com
  - outlook.office365.com
  - mail.yahoo.com
url_patterns:
  - /mail/**
  - /inbox**
tags:
  - email
  - gmail
  - outlook
  - webmail
  - messaging
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_select_option
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - email-webmail

---

# Webmail Automation

## Gmail

**Navigation**: `https://mail.google.com`

### Reading Email
- Inbox is the default view — emails listed with sender, subject, snippet, date
- Click an email row to open it
- Use the back arrow (←) or click "Inbox" in the sidebar to return to the list
- Star emails by clicking the star icon (☆) on each row
- Labels/categories tabs: Primary, Social, Promotions, Updates, Forums (if enabled)

### Composing Email
1. Click the "Compose" button (top-left, above the folder sidebar)
2. A compose window appears (modal or full-page)
3. Fill in "To" field — type email address, press Tab or Enter to confirm
4. "Cc" and "Bcc" fields: click the "Cc" / "Bcc" links next to the "To" field to reveal them
5. Fill in Subject line
6. Type the email body in the large text area (supports basic formatting toolbar)
7. Click "Send" button (bottom-left of compose window)

### Replying/Forwarding
- At the bottom of an open email, click "Reply", "Reply all", or "Forward"
- The compose area appears inline with the original message quoted below
- Type the reply and click "Send"

### Attachments
- Click the paperclip icon (📎) in the compose toolbar to attach files
- Drag and drop files onto the compose window
- Google Drive icon (△) to insert Drive files as links

### Search
- Search bar at the top: type keywords, sender, subject, etc.
- Advanced search: click the filter icon in the search bar for detailed options (from, to, subject, has attachment, date range)

### Gotchas
- Gmail loads slowly on first visit — wait for the inbox to fully render
- The compose window can be minimized/popped out — make sure you're interacting with the right window
- "Undo Send" notification appears briefly after sending — don't confuse this with a send failure
- Gmail uses complex DOM — elements have auto-generated class names that change frequently
- "Smart Compose" autocomplete may interfere with typing — press Escape to dismiss suggestions

## Outlook (Web)

**Navigation**: `https://outlook.live.com` (personal) or `https://outlook.office365.com` (work)

### Reading Email
- Inbox list on the left, reading pane on the right (default layout)
- Click an email in the list to preview in the reading pane
- Double-click or click "Open in new window" for full view
- Folder navigation in the left sidebar: Inbox, Drafts, Sent, Deleted, Junk

### Composing Email
1. Click "New mail" or "New message" button (top-left)
2. A compose pane opens (top of the email list or full-page)
3. Fill in To, Cc, Bcc, Subject, Body
4. Click "Send"

### Gotchas
- Outlook Web has multiple layout modes — the compose area position varies
- "Focused Inbox" splits the inbox into "Focused" and "Other" tabs — check both
- Rich text editor has a formatting toolbar that can be toggled
- Calendar integration may show overlays

## Yahoo Mail

**Navigation**: `https://mail.yahoo.com`

### Composing
1. Click "Compose" button
2. Fill in To, Subject, Body
3. Click "Send"

### Gotchas
- Aggressive ad placement — ads may appear in the inbox list and sidebar
- Promotional banners can overlay the compose area

## General Email Tips

- Always verify the recipient email address before sending
- For replies, check that the correct "To" addresses are listed (watch out for reply vs. reply-all)
- Large attachments may take time to upload — wait for the attachment indicator to show completion
- Check the "Sent" folder to verify the email was sent successfully
- Drafts are usually auto-saved — look in the "Drafts" folder if the compose window was closed accidentally
- Be careful with "Send" buttons — some webmail clients have send confirmations, others send immediately
- Format emails as plain text for maximum compatibility, or use the formatting toolbar for HTML emails
