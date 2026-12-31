import { query } from "@anthropic-ai/claude-agent-sdk";

// 격리하려고 빈 목록을 줬다: 훅과 CLAUDE.md가 모두 빠진다.
export function isolated(prompt: string) {
  return query({ prompt, options: { settingSources: [] } });
}

// 프로젝트 파일만 읽는다.
export function projectOnly(prompt: string) {
  return query({
    prompt,
    options: { settingSources: ["project"] },
  });
}
