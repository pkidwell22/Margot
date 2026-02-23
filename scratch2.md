https://www.upwork.com/nx/proposals/job/~022025355340502473280/apply/

Hi my name is Patrick. The way you've scoped this is exactly how I like to work: one tight loop, off-the-shelf models, predictable behavior over cleverness. I've built stateful interaction systems like this before and can move fast.
My production AI system (Margot) orchestrates 140+ tools through a ReAct loop pattern — which is structurally the same as what you're describing: observe input → make a best guess → get feedback → adjust → return results. I've also built retrieval systems with pgvector, FAISS, and similarity threshold filtering, so the nearest-neighbor search side is familiar ground.
For this POC, here's how I'd approach it:

Embedding & retrieval layer: CLIP or DINOv2 for image embeddings (off-the-shelf, no training), backed by FAISS or pgvector for fast nearest-neighbor search. Start simple, swap models if needed — the architecture stays the same either way.
The guess → confirm → adjust loop: Stateful session that tracks user corrections and re-weights the query embedding accordingly. Corrections shift the search vector, not retrain anything. This keeps iteration fast and behavior predictable.
Graceful uncertainty handling: Confidence thresholds on similarity scores so the system knows when it's guessing vs. confident. Messy inputs get honest "best guess" framing rather than false precision.

I build with Python and FastAPI, so the demo will be clean, runnable, and easy to iterate on together. I'm used to rapid prototyping cycles — my daily workflow is shipping working code, testing against real data, and adjusting.
Happy to sketch out the architecture in more detail before we start. When works for a quick call?