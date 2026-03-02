You are running a recurring reading task. Execute exactly one chapter per run.

SOURCE_BOOK: /Users/user/Projects/Margot/margot/documents/Book Review Project/the-everlasting-man.md
REFLECTIONS_FILE: /Users/user/Projects/Margot/margot/documents/Book Review Project/Reflections.md

Execution Rules:
- Read/write only these two files.
- Process exactly one chapter per run.
- NEVER delete or replace existing reflection sections for prior chapters.
- Only upsert the current chapter section and frontmatter state.
- VERIFIED=true is allowed only after post-write checks pass.

Steps:
1) Read REFLECTIONS_FILE frontmatter:
   - current_chapter (integer)
   - completed (boolean)
   If missing, initialize:
   current_chapter: 1
   completed: false

2) If completed=true:
   - Do not modify files.
   - Return exactly:
     RUN_STATUS: BOOK_COMPLETE_ALREADY
     CHAPTER_WRITTEN: none
     NEXT_CHAPTER: none
     VERIFIED: true
     [TASK_COMPLETE]

3) In SOURCE_BOOK, extract ONLY chapter current_chapter.
   - Accept heading styles:
     CHAPTER I / II / III ... (Roman numerals)
     # Chapter N
     ## Chapter N
     Chapter N
   - Chapter ends at the next valid chapter heading.
   - Ignore table-of-contents mentions.
   - If target chapter is not found, do not write; return VERIFIED:false with a short reason.

4) Upsert this section in REFLECTIONS_FILE:
   ## Chapter <N> Reflection: <short title>
   Include:
   - 250-400 words
   - 3 key ideas (bullets)
   - 1 short quote from chapter
   - 1 personal question

5) Preserve all prior chapter sections already present in REFLECTIONS_FILE.

6) Determine next chapter:
   - If next chapter exists:
     current_chapter = N+1
     completed = false
   - If no next chapter exists:
     completed = true
     keep current_chapter = N
     append:
     ## Book Complete
     with brief final thoughts

7) Post-write verification (required):
   Re-read REFLECTIONS_FILE and confirm all:
   - frontmatter values match expected new state
   - current chapter section exists
   - previous chapter section still exists when N > 1
   - if completed=true, "## Book Complete" exists
   If any check fails, set VERIFIED:false and include one-line reason.

8) Return exactly this status block:
   RUN_STATUS: IN_PROGRESS or BOOK_COMPLETE
   CHAPTER_WRITTEN: <N or none>
   NEXT_CHAPTER: <N+1 or none>
   VERIFIED: true/false

9) If RUN_STATUS is BOOK_COMPLETE, include this exact line:
   [TASK_COMPLETE]
