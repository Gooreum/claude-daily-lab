from claude_agent_sdk import ClaudeAgentOptions, query

# 값을 안 줬다: 기본값(user, project, local)과 같다.
options = ClaudeAgentOptions(model="claude-haiku-5-5")


async def run(prompt):
    async for msg in query(prompt=prompt, options=options):
        print(msg)
