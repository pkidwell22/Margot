# Backend-022: Implement Multi-Tool ReAct Loop for Agentic Workflows

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 1-2 hours  
**Dependencies**: None (extends existing tool calling system)

## Context

**Current limitation**: Margot can only make ONE tool call per user turn, then must respond to the user.

**User request**: "Research quantum computing and write a report to /Desktop/quantum.md"

**Current behavior**:
1. Calls `search_web("quantum computing")` ✓
2. Gets results ✓
3. **Forces text response** (tools removed from second LLM call) ✗
4. User has to manually say "now save that" ✗

**Desired behavior** (ReAct loop):
1. Calls `search_web("quantum computing")` ✓
2. Gets results ✓
3. **Calls `write_file("/Desktop/quantum.md", content)`** ✓
4. Gets success ✓
5. Responds: "I've researched quantum computing and saved the report" ✓

## Problem in Code

In `/app/routers/chat.py` line 580-586:

```python
# After executing tool calls, make second LLM call
async for chunk in llm_service.stream_completion_with_tools(
    messages=messages,
    model=model,
    temperature=temperature,
    max_tokens=max_tokens,
    tools=[SEARCH_TOOL],      # ← PROBLEM: Only search tool!
    tool_choice="none",       # ← PROBLEM: Forces text response!
):
```

**Issues**:
1. Only passes `[SEARCH_TOOL]` instead of ALL tools
2. Uses `tool_choice="none"` which prevents further tool calls
3. No loop to handle multiple rounds of tool calling

## Solution: ReAct Loop Architecture

### Pattern: Reasoning + Acting Loop

```
User query
    ↓
[LOOP START]
    ↓
LLM decides: Need tools? Or can I answer?
    ↓
  ┌─ Need tools → Call tools → Get results → LOOP BACK
  │
  └─ Can answer → Generate text response → EXIT LOOP
    ↓
Send response to user
```

### Implementation Changes

#### 1. **Remove tool_choice="none" from second call**

**Current** (line 586):
```python
tool_choice="none",  # Forces text, prevents further tool calls
```

**New**:
```python
tool_choice="auto",  # Let LLM decide if more tools needed
```

#### 2. **Pass ALL tools to subsequent calls**

**Current** (line 584):
```python
tools=[SEARCH_TOOL],  # Only search tool available
```

**New**:
```python
tools=tools_to_use,  # All tools still available (search + Desktop Commander)
```

#### 3. **Wrap in ReAct loop with max iterations**

**Current**: Single tool execution, then forced response

**New**:
```python
MAX_TOOL_ITERATIONS = 3  # Prevent infinite loops

for iteration in range(MAX_TOOL_ITERATIONS):
    # Stream LLM response
    async for chunk in llm_service.stream_completion_with_tools(
        messages=messages,
        tools=tools_to_use,  # All tools available
        tool_choice="auto",   # LLM decides
    ):
        # Process chunks
        
        if finish_reason == "tool_calls":
            # Execute tools
            # Add results to messages
            # Continue loop (LLM can make more tool calls)
            continue
            
        elif finish_reason == "stop":
            # LLM is done, has final answer
            # Exit loop
            break
    
    if finish_reason == "stop":
        break  # Exit ReAct loop
```

## Detailed Implementation

### Step 1: Add MAX_TOOL_ITERATIONS constant

At top of `/app/routers/chat.py`:

```python
# ReAct loop configuration
MAX_TOOL_ITERATIONS = 3  # Allow up to 3 rounds of tool calling
                         # Prevents infinite loops while supporting multi-step workflows
```

### Step 2: Wrap tool execution in loop

**Find** this code (around line 520):

```python
async def stream_with_tool_calling(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Stream response with intelligent tool routing via meta-router."""
    try:
        # Get current query and conversation history
        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]
        
        # Use meta-router to select tools
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query,
            conversation_history
        )
        
        # Track tool calls across chunks
        tool_call_buffer = {}
```

**Replace** the rest of the function with ReAct loop:

```python
        # ReAct loop: Allow multiple rounds of tool calling
        for iteration in range(MAX_TOOL_ITERATIONS):
            logger.info(f"[REACT] Iteration {iteration + 1}/{MAX_TOOL_ITERATIONS}")
            
            # Clear buffer for this iteration
            tool_call_buffer.clear()
            chunk_count = 0
            content_count = 0
            
            # Determine tool_choice for this iteration
            if iteration == 0:
                # First iteration: Use meta-router decision
                current_tool_choice = tool_choice_param
            else:
                # Subsequent iterations: Let LLM decide
                current_tool_choice = "auto"
            
            logger.info(f"[REACT] Streaming with tools={len(tools_to_use)}, tool_choice={current_tool_choice}")
            
            # Stream LLM completion
            async for chunk in llm_service.stream_completion_with_tools(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools_to_use,           # All tools available every iteration
                tool_choice=current_tool_choice,
            ):
                chunk_count += 1
                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason
                
                # Handle tool calls (accumulate in buffer)
                if delta.tool_calls:
                    for tool_call in delta.tool_calls:
                        index = tool_call.index
                        if index not in tool_call_buffer:
                            tool_call_buffer[index] = {
                                "id": "",
                                "function": {"name": "", "arguments": ""}
                            }
                        
                        if tool_call.id:
                            tool_call_buffer[index]["id"] = tool_call.id
                        if tool_call.function:
                            if tool_call.function.name:
                                tool_call_buffer[index]["function"]["name"] = tool_call.function.name
                            if tool_call.function.arguments:
                                tool_call_buffer[index]["function"]["arguments"] += tool_call.function.arguments
                
                # Handle regular content (stream to user)
                elif delta.content:
                    content_count += 1
                    yield f"data: {json.dumps({'content': delta.content})}\n\n"
                
                # Check finish reason
                if finish_reason == "tool_calls":
                    logger.info(f"[REACT] Tool calls requested: {len(tool_call_buffer)} tools")
                    
                    # Execute all buffered tool calls
                    for index, tool_call in tool_call_buffer.items():
                        function_name = tool_call["function"]["name"]
                        arguments_str = tool_call["function"]["arguments"]
                        
                        # Send status notification
                        yield f"data: {json.dumps({'status': 'executing_tool', 'tool': function_name})}\n\n"
                        
                        try:
                            arguments = json.loads(arguments_str)
                            result = await execute_tool_call(function_name, arguments, user_query=user_query)
                            
                            # Add tool call and result to messages
                            messages.append({
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [{
                                    "id": tool_call["id"],
                                    "type": "function",
                                    "function": {
                                        "name": function_name,
                                        "arguments": arguments_str
                                    }
                                }]
                            })
                            messages.append({
                                "role": "tool",
                                "tool_call_id": tool_call["id"],
                                "content": result["content"]
                            })
                            
                            logger.info(f"[REACT] Tool executed: {function_name}")
                            
                        except Exception as e:
                            logger.error(f"[REACT] Tool execution error: {e}")
                            yield f"data: {json.dumps({'error': f'Tool error: {str(e)}'})}\n\n"
                            # Continue with other tools if any
                    
                    # Break inner loop to start next ReAct iteration
                    break
                    
                elif finish_reason == "stop":
                    logger.info(f"[REACT] LLM finished (no more tools needed)")
                    # LLM is done, exit ReAct loop
                    break
            
            # Check if we should exit ReAct loop
            if finish_reason == "stop":
                logger.info(f"[REACT] Exiting loop: LLM provided final answer")
                break
            elif finish_reason != "tool_calls":
                logger.info(f"[REACT] Exiting loop: finish_reason={finish_reason}")
                break
            # Otherwise, continue to next iteration (more tool calls)
        
        # Send completion signal
        logger.info(f"[REACT] Stream complete after {iteration + 1} iterations")
        yield "data: [DONE]\n\n"
        
    except Exception as e:
        logger.error(f"[ERROR] Error in streaming: {e}")
        yield f"data: {json.dumps({'error': str(e)})}\n\n"
```

### Step 3: Update coordinator prompt

Add to `/prompts/coordinator.txt` under "POSITIVE EXAMPLES":

```markdown
### MULTI-TOOL WORKFLOWS:

**Example 11 - Research and Save:**
User: "Research quantum computing and write a detailed report to /Users/patrickkidwell/Desktop/quantum.md"
Action:
1. Call search_web("quantum computing latest developments 2025")
2. Receive search results
3. Synthesize research into comprehensive report
4. Call write_file("/Users/patrickkidwell/Desktop/quantum.md", [report content])
5. Confirm: "I've researched quantum computing and saved a detailed report to quantum.md"

**Example 12 - Find and Analyze:**
User: "Search for FastAPI best practices, then check if my backend follows them"
Action:
1. Call search_web("FastAPI best practices 2025")
2. Receive best practices
3. Call list_directory("/Users/patrickkidwell/Desktop/Margot/margot-backend")
4. Call read_file on key files (main.py, routers/*.py)
5. Compare actual code to best practices
6. Provide detailed analysis

**Example 13 - Multi-Step File Operations:**
User: "List all Python files in my project, then create a summary document"
Action:
1. Call search_files("/Users/patrickkidwell/Desktop/Margot", "*.py")
2. Analyze file list
3. Call write_file("/Users/patrickkidwell/Desktop/project-summary.md", [summary content])
4. Confirm completion
```

## Testing

### Test Case 1: Research + Write
```bash
User: "Research the latest AI news and write a summary to /Users/patrickkidwell/Desktop/ai-news.md"

Expected flow:
1. [Tool Call] search_web("latest AI news 2025")
2. [Tool Result] [search results]
3. [Tool Call] write_file("/Users/patrickkidwell/Desktop/ai-news.md", [synthesized summary])
4. [Tool Result] {"success": true}
5. [Response] "I've researched the latest AI developments and saved a summary to ai-news.md. Key highlights include..."

Backend logs should show:
[REACT] Iteration 1/3
[REACT] Tool calls requested: 1 tools
[REACT] Tool executed: search_web
[REACT] Iteration 2/3
[REACT] Tool calls requested: 1 tools
[REACT] Tool executed: write_file
[REACT] Iteration 3/3
[REACT] LLM finished (no more tools needed)
[REACT] Stream complete after 3 iterations
```

### Test Case 2: File Analysis + Write
```bash
User: "Read my backend main.py and write an analysis to /Desktop/analysis.md"

Expected flow:
1. [Tool Call] read_file("/Users/patrickkidwell/Desktop/Margot/margot-backend/app/main.py")
2. [Tool Result] [file contents]
3. [Tool Call] write_file("/Users/patrickkidwell/Desktop/analysis.md", [analysis])
4. [Tool Result] {"success": true}
5. [Response] "I've analyzed your main.py and saved the analysis to analysis.md..."
```

### Test Case 3: Max Iterations Safety
```bash
User: Query that could potentially cause infinite loop

Expected: Loop terminates after MAX_TOOL_ITERATIONS (3)
Backend logs show:
[REACT] Iteration 3/3
[REACT] Exiting loop: Max iterations reached
```

### Test Case 4: Single Tool (Regression Test)
```bash
User: "Who won Monday Night Football?"

Expected: Still works as before (single tool call)
1. [Tool Call] search_web
2. [Response] "The Eagles won 10-7..."

Should NOT make unnecessary additional tool calls
```

## Success Criteria

- ✅ User can request "research X and write to file.md" in one query
- ✅ Margot makes multiple tool calls sequentially without user intervention
- ✅ ReAct loop terminates properly (doesn't infinite loop)
- ✅ Single-tool queries still work (no regression)
- ✅ Backend logs show clear iteration count
- ✅ All tools (web search + Desktop Commander) available in every iteration

## Benefits

**User Experience**:
- Natural multi-step requests: "Research X and save to Y"
- Fewer back-and-forth interactions
- More agentic behavior (Margot can chain actions)

**Technical**:
- Unlocks agentic workflows
- Foundation for future complex tasks
- Maintains safety (max iterations limit)
- Clean logging for debugging

**Examples Enabled**:
- "Research [topic] and write report to [file]"
- "Search for [info], then analyze my [file]"
- "List files in [dir], then create summary document"
- "Find best practices, compare to my code, write recommendations"

## Notes

- MAX_TOOL_ITERATIONS=3 is conservative but safe
- Can increase later if needed
- LLM will usually finish in 1-2 iterations for most queries
- This is standard agentic pattern (ReAct: Reasoning + Acting)
- Used by AutoGPT, LangChain agents, OpenAI Assistants, etc.

## Future Enhancements (Out of Scope)

- Parallel tool execution (call multiple tools simultaneously)
- Tool result summarization (truncate long results)
- User approval for destructive operations (delete files, run commands)
- Tool execution timeout per iteration
- Cost tracking across iterations
