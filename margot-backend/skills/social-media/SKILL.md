---
name: social-media
description: Social media interaction patterns for Twitter/X, Facebook, Instagram, Reddit, and YouTube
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
  - post on twitter
  - tweet
  - facebook post
  - reddit post
  - youtube video
  - social media
  - check social
  - browse feed
domains:
  - twitter.com
  - x.com
  - facebook.com
  - instagram.com
  - reddit.com
  - youtube.com
url_patterns:
  - /compose/**
  - /status/**
  - /watch**
  - /r/**
tags:
  - social
  - twitter
  - facebook
  - reddit
  - youtube
  - posting
max_context_tokens: 1400
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - social-media

---

# Social Media Interaction Patterns

## Twitter / X

**Navigation**: `https://x.com` (redirects from twitter.com)

**Composing a tweet**:
1. Click the "Post" button (bottom-left sidebar on desktop) or the floating compose button
2. The compose modal appears with a text area
3. Type the tweet text (280 character limit)
4. Optionally: add media (image/video button), poll, emoji, schedule
5. Click "Post" button in the compose dialog

**Browsing feed**:
- The home feed loads with infinite scroll
- Each tweet has: author name/handle, text content, engagement buttons (reply, repost, like, share, bookmark)
- Click a tweet to see the full thread and replies

**Search**: Use the search bar (top-right on desktop) or navigate to `x.com/search`

**Profile**: Navigate to `x.com/{username}` to see a user's profile and tweets

**Gotchas**:
- X heavily uses JavaScript rendering — content loads dynamically
- Login wall: X may require login to view content beyond the first few tweets
- Rate limiting: X may show "Rate limit exceeded" for rapid interactions
- The compose modal can be dismissive — clicking outside it may close without warning

## YouTube

**Navigation**: `https://www.youtube.com`

**Searching for videos**:
1. Click the search bar at the top
2. Type the search query
3. Press Enter
4. Results appear as a list/grid of video cards

**Watching a video**:
- Click a video thumbnail or title to navigate to the watch page
- Video URL format: `youtube.com/watch?v={VIDEO_ID}`
- Controls: play/pause, volume, fullscreen, speed, captions (settings gear icon)
- Related videos appear on the right sidebar (desktop) or below (mobile)

**Comments**: Scroll down below the video to load comments. Comments use infinite scroll.

**Gotchas**:
- Ad overlays may block interaction — look for "Skip Ad" button (appears after 5 seconds)
- Cookie consent dialog on first visit (especially EU)
- Login prompt may overlay the page when trying to like, comment, or subscribe
- Age-restricted content requires login

## Reddit

**Navigation**: `https://www.reddit.com` (new Reddit) or `old.reddit.com` (classic)

**Browsing**:
- Subreddits: `reddit.com/r/{subreddit}`
- Posts appear as cards in the feed with title, votes, comment count
- Click a post title to view the full post and comments
- Sort options: Hot, New, Top, Rising (tabs near the top)

**Posting**:
1. Navigate to the target subreddit
2. Click "Create Post" or the "+" button
3. Select post type: Text, Image/Video, Link, Poll
4. Fill in Title (required) and Body/URL
5. Click "Post" button

**Gotchas**:
- Reddit has two UI versions (new and old) — element selectors differ dramatically
- Login walls and "Use the app" nag screens appear frequently on mobile-sized viewports
- NSFW content may require age verification click-through
- Subreddit rules may require specific post formatting (flairs, title prefixes)

## Facebook

**Navigation**: `https://www.facebook.com`

**Key pages**:
- News Feed: `facebook.com` (home)
- Profile: `facebook.com/{username}` or `facebook.com/profile.php?id={id}`
- Groups: `facebook.com/groups/{group_name_or_id}`
- Marketplace: `facebook.com/marketplace`

**Creating a post**:
1. Click the "What's on your mind?" text area at the top of the feed or profile
2. The create post modal opens
3. Type the post content
4. Optionally add: photos/video, feeling/activity, tag people, location
5. Select audience (Public, Friends, Only me) from the dropdown
6. Click "Post"

**Gotchas**:
- Facebook requires login for virtually all content
- Complex dynamic UI with nested iframes and modals
- Messenger overlay may intercept clicks
- Cookie consent and notification permission prompts on first visit
- Content is heavily personalized — different users see different feeds

## General Tips

- Social media sites change their UI frequently — selectors may break
- Always verify you're interacting with the intended element, as dynamic feeds shift content positions
- Login is usually required for posting/interacting — handle authentication first
- Be cautious with automated posting — platforms may flag accounts for spam
- Infinite scroll is the default for all major social feeds — set limits on how much to scroll
