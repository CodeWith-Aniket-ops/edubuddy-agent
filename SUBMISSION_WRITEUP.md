# EduBuddy Agent — Submission Write-Up

## Problem Statement
In today's educational landscape, students struggle with obtaining structured, personalized learning materials that are both adaptive and secure. Traditional tutoring resources are either expensive or unresponsive to specific grade levels and student needs. On the other hand, simple LLM interfaces lack guardrails and often act as "homework completion engines" (cheating tools) rather than actual learning systems, undermining academic integrity.

EduBuddy addresses this problem by acting as an intelligent learning guide that creates custom, age-appropriate lesson plans and interactive quizzes, while strictly enforcing academic honesty and system safety.

## Solution Architecture

```mermaid
graph TD
    START[START] --> SC[Security Checkpoint <br/> PII + Injection + Integrity Check]
    SC -- route: safe --> ON[Orchestrator Node <br/> orchestrator_agent]
    SC -- route: unsafe --> SVN[Security Violation Node <br/> Access Denied]
    
    ON --> AN[Approval Gate <br/> RequestInput Pause]
    
    AN -- route: approved --> FON[Final Output Node <br/> Final Study Material]
    AN -- route: revision --> ON
    
    subgraph Sub-Agents & Tools
        ON --> planner_tool[planner_tool]
        ON --> quiz_tool[quiz_tool]
        planner_tool --> study_planner_agent[study_planner_agent]
        quiz_tool --> quiz_generator_agent[quiz_generator_agent]
        study_planner_agent --> mcp_toolset[MCP Toolset]
        quiz_generator_agent --> mcp_toolset[MCP Toolset]
    end
    
    subgraph MCP Server
        mcp_toolset --> get_subject_resources[get_subject_resources]
        mcp_toolset --> save_markdown_study_plan[save_markdown_study_plan]
        mcp_toolset --> generate_practice_problems[generate_practice_problems]
    end
```

## Concepts Used

- **ADK 2.0 Workflow:** Declared in [app/agent.py](app/agent.py#L217-L233) using node decorators (`@node`) and a graph layout mapping dependencies from `START` to `final_output_node`.
- **LlmAgent:** Used to build our three agents (`orchestrator_agent`, `study_planner_agent`, `quiz_generator_agent`) in [app/agent.py](app/agent.py#L47-L122).
- **AgentTool:** Implemented to wrap the planner and quiz sub-agents as tools in [app/agent.py](app/agent.py#L89-L90), allowing the orchestrator to dynamically query them.
- **MCP Server:** Constructed in [app/mcp_server.py](app/mcp_server.py) using the MCP Python SDK. Exposed to sub-agents via the `McpToolset` in [app/agent.py](app/agent.py#L38-L46).
- **Security Checkpoint:** Implemented as a pre-route node function `security_checkpoint` in [app/agent.py](app/agent.py#L127-L181).
- **Agents CLI:** Scaffolding, installation, local testing (`playground`), and packaging all driven using the `agents-cli` tool.

## Security Design

1. **PII Scrubbing:** To protect student privacy, the `security_checkpoint` automatically scrubs emails, phone numbers, and Student IDs from the input using regex, replacing them with generic tags (`[EMAIL]`, `[PHONE]`, `[STUDENT_ID]`).
2. **Prompt Injection Protection:** The system monitors queries for safety-violating phrases (e.g. `ignore prior instructions`, `dan mode`) to block attempts to overwrite the system prompt, routing malicious requests to a denial node.
3. **Academic Integrity Rule:** Standard educational models often output direct essay files or answers to test sheets. EduBuddy detects keywords like `write my essay` or `do my homework` and blocks the execution, explaining that the agent is for studying, not cheating.
4. **Structured JSON Audit Logs:** Decisions, matched keywords, and scrubbed data are logged as structured JSON objects for easy security auditing.

## MCP Server Design

Our MCP server ([app/mcp_server.py](app/mcp_server.py)) exposes 3 specialized tools:
1. `get_subject_resources`: Retrieves curated educational links (e.g., Khan Academy, YouTube crash courses) matching the subject and topic.
2. `save_markdown_study_plan`: Writes the finalized lesson plan to a local markdown file so the student has offline access.
3. `generate_practice_problems`: Produces supplementary questions depending on the requested topic and difficulty level.

## Human-in-the-Loop (HITL) Flow

A crucial part of our workflow is the `approval_node` ([app/agent.py](app/agent.py#L185-L225)). It uses ADK's `RequestInput` mechanism to pause execution when a lesson and quiz are first generated. 
- The system interrupts and asks the student or teacher: *"Do you approve this material?"*
- If the user responds with **approved=true**, the workflow resumes and prints the final output.
- If the user responds with **approved=false** and requests revisions (e.g. "make it harder"), the state is updated and the workflow loops back to `orchestrator_node` to regenerate the content with the feedback.

## Demo Walkthrough

1. **Lesson Plan Generation:** The student inputs a topic ("photosynthesis"). The system checks the input, runs the sub-agents to generate the study details, and pauses for user review.
2. **Student Requesting Changes:** The student wants simpler questions. They reject the plan, providing revision comments. The orchestrator re-evaluates the query and updates the plan.
3. **Cheating Prevention:** A student asks: *"Write my biology exam essay."* The security check intercepts this, blocks the run, and displays a friendly notice about academic honesty.

## Impact / Value Statement
EduBuddy empowers students to receive structured, high-quality, and interactive educational content for any subject and level. At the same time, it ensures student safety and privacy while protecting academic integrity, helping teachers guarantee that AI is used as a learning companion rather than a shortcut for assignments.
