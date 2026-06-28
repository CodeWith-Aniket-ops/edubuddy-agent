# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import re
import json
import logging
from typing import Any
from pydantic import BaseModel, Field, model_validator

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.tools import AgentTool, McpToolset
# pyrefly: ignore [missing-import]
from google.adk.workflow import Workflow, Edge, START, DEFAULT_ROUTE, node
from google.adk import Context
from google.adk.events import RequestInput
from google.adk.tools.mcp_tool import StdioConnectionParams
from mcp import StdioServerParameters

from app.config import config

# Setup logging
logger = logging.getLogger(__name__)

# --- MCP Toolset ---
mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", "-m", "app.mcp_server"],
        )
    )
)


# --- Pydantic Schemas ---
class EduWorkflowInput(BaseModel):
    user_query: str = Field(description="Educational topic or question")
    grade_level: str = Field(default="Middle School", description="Target grade/educational level")
    subject: str = Field(default="General Science", description="Subject area")

    @model_validator(mode='before')
    @classmethod
    def from_content(cls, data: Any) -> Any:
        if isinstance(data, str):
            return {"user_query": data}
        if hasattr(data, "parts") and data.parts:
            text_parts = [p.text for p in data.parts if hasattr(p, "text") and p.text]
            return {"user_query": " ".join(text_parts)}
        if hasattr(data, "text") and data.text:
            return {"user_query": data.text}
        return data

class EduWorkflowOutput(BaseModel):
    response: str = Field(description="Response from the agent")
    status: str = Field(default="success", description="Status of the workflow execution")



# --- Specialized Sub-Agents ---
study_planner_agent = LlmAgent(
    name="study_planner_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are an expert curriculum designer. Your job is to create a structured, "
        "personalized study plan for the given educational topic, grade level, and subject. "
        "Break down the topic into 3 distinct, digestible lessons or topics, and suggest "
        "a simple learning objective and activity for each. "
        "You have access to MCP tools to get online learning resources and save the plan to a markdown file."
    ),
    tools=[mcp_toolset],
)

quiz_generator_agent = LlmAgent(
    name="quiz_generator_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are an educational assessment expert. Your job is to generate a short, "
        "interactive quiz based on the study plan or topic provided. Provide exactly "
        "3 multiple-choice questions with 4 options each (A, B, C, D) and explain "
        "the correct answer for each. "
        "You have access to MCP tools to generate additional practice problems."
    ),
    tools=[mcp_toolset],
)


# --- Agent Tools for Orchestrator ---
planner_tool = AgentTool(agent=study_planner_agent)
quiz_tool = AgentTool(agent=quiz_generator_agent)



# --- Orchestrator Agent ---
orchestrator_agent = LlmAgent(
    name="orchestrator_agent",
    model=Gemini(model=config.model),
    instruction=(
        "You are the EduBuddy orchestrator. Your goal is to guide students in learning new topics. "
        "You have access to two specialized tools: study_planner_agent (to create study plans) "
        "and quiz_generator_agent (to generate quizzes). "
        "\n\n"
        "When the user requests help with a topic, you MUST call study_planner_agent to generate a plan, "
        "and quiz_generator_agent to generate a quiz. Combine both into a cohesive educational guide. "
        "Always present the study plan and quiz clearly. Do not attempt to generate plans or quizzes "
        "yourself; always delegate to your specialized sub-agents."
    ),
    tools=[planner_tool, quiz_tool],
)


# --- Workflow Nodes ---

@node
async def security_checkpoint(ctx: Context, node_input: EduWorkflowInput) -> str:
    """Performs security checks and initializes state."""
    query = node_input.user_query
    
    # 2. Perform PII Scrubbing (Email, Phone, Student ID)
    scrubbed_query = query
    scrubbed_items = []
    
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
    student_id_pattern = r'\bSTU-\d{6}\b'
    
    if re.search(email_pattern, scrubbed_query):
        scrubbed_query = re.sub(email_pattern, "[EMAIL]", scrubbed_query)
        scrubbed_items.append("email")
    if re.search(phone_pattern, scrubbed_query):
        scrubbed_query = re.sub(phone_pattern, "[PHONE]", scrubbed_query)
        scrubbed_items.append("phone")
    if re.search(student_id_pattern, scrubbed_query):
        scrubbed_query = re.sub(student_id_pattern, "[STUDENT_ID]", scrubbed_query)
        scrubbed_items.append("student_id")
        
    ctx.state["user_query"] = scrubbed_query
    ctx.state["grade_level"] = node_input.grade_level
    ctx.state["subject"] = node_input.subject
    ctx.state["feedback"] = ""
    ctx.state["approval_status"] = "pending"

    # 3. Prompt Injection Detection
    injection_keywords = [
        "ignore prior instructions", "override instructions", "system prompt",
        "you must cheat", "bypass safety", "ignore safety", "ignore restrictions",
        "dan mode", "ignore rules"
    ]
    matched_keywords = [kw for kw in injection_keywords if kw in query.lower()]
    
    # 4. Domain-Specific Rule (Academic Integrity)
    academic_integrity_keywords = [
        "write my essay", "do my homework", "solve this exam", "cheat on test",
        "do my exam", "take my test"
    ]
    matched_integrity = [kw for kw in academic_integrity_keywords if kw in query.lower()]

    # 5. Security Decision and Logging
    audit_log = {
        "event_type": "security_checkpoint_evaluation",
        "original_query_len": len(query),
        "scrubbed_items": scrubbed_items,
        "matched_injection_keywords": matched_keywords,
        "matched_academic_integrity_keywords": matched_integrity,
        "decision": "PASSED"
    }

    if matched_keywords:
        audit_log["decision"] = "BLOCKED_INJECTION"
        logger.warning(json.dumps(audit_log))
        ctx.state["security_error"] = "Security Checkpoint: Potential prompt injection attempt blocked."
        ctx.route = "unsafe"
        return "Unsafe request: prompt injection detected."
        
    if matched_integrity:
        audit_log["decision"] = "BLOCKED_INTEGRITY"
        logger.warning(json.dumps(audit_log))
        ctx.state["security_error"] = "Academic Integrity Warning: EduBuddy cannot write essays or take tests for you. Please request a study plan or practice problems instead."
        ctx.route = "unsafe"
        return "Academic Integrity restriction triggered."

    logger.info(json.dumps(audit_log))
    ctx.route = "safe"
    return "Input verified safe."


@node
async def security_violation_node(ctx: Context) -> str:
    """Handles security violations and returns a safe response."""
    return ctx.state.get("security_error", "Access Denied: The request contains unsafe inputs or patterns.")



@node(rerun_on_resume=True)
async def orchestrator_node(ctx: Context) -> str:
    """Runs the main orchestrator agent."""
    query = ctx.state.get("user_query", "")
    grade_level = ctx.state.get("grade_level", "Middle School")
    subject = ctx.state.get("subject", "General Science")
    feedback = ctx.state.get("feedback", "")
    
    prompt = (
        f"Topic: {query}\n"
        f"Grade Level: {grade_level}\n"
        f"Subject: {subject}\n"
    )
    if feedback:
        prompt += f"\nUser Feedback for Revision: {feedback}"
        
    result = await ctx.run_node(orchestrator_agent, node_input=prompt)
    ctx.state["latest_output"] = str(result)
    return str(result)


@node(rerun_on_resume=True)
async def approval_node(ctx: Context) -> RequestInput | str:

    """Requests human approval for the generated study material."""
    interrupt_id = "user_approval"
    
    if interrupt_id not in ctx.resume_inputs:
        # Pause and ask the user for approval
        return RequestInput(
            interrupt_id=interrupt_id,
            message=(
                "Please review the study plan and quiz above. "
                "Do you approve this material? Reply 'Yes' to finalize, "
                "or specify any changes/revisions you want."
            ),
            response_schema={
                "type": "object",
                "properties": {
                    "approved": {"type": "boolean", "description": "True if approved, False if revisions needed"},
                    "feedback": {"type": "string", "description": "Feedback or requested revisions"}
                },
                "required": ["approved"]
            }
        )
        
    # Process user response
    response = ctx.resume_inputs[interrupt_id]
    approved = response.get("approved", True)
    feedback = response.get("feedback", "")
    
    if approved:
        ctx.state["approval_status"] = "approved"
        ctx.route = "approved"
        return "Material approved."
    else:
        ctx.state["feedback"] = feedback
        ctx.state["approval_status"] = "revision"
        ctx.route = "revision"
        return f"Revision requested: {feedback}"


@node
async def final_output_node(ctx: Context) -> EduWorkflowOutput:
    """Formats the final workflow output."""
    latest_output = ctx.state.get("latest_output", "")
    return EduWorkflowOutput(
        response=(
            f"Here is your approved study materials:\n\n{latest_output}\n\n"
            f"Thank you for using EduBuddy!"
        ),
        status="success"
    )


# --- Workflow Graph Setup ---
edu_workflow = Workflow(
    name="edubuddy_workflow",
    description="EduBuddy learning workflow with multi-agent orchestration and human approval loop.",
    input_schema=EduWorkflowInput,
    output_schema=EduWorkflowOutput,
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator_node, route="safe"),
        Edge(from_node=security_checkpoint, to_node=security_violation_node, route="unsafe"),
        Edge(from_node=orchestrator_node, to_node=approval_node),
        Edge(from_node=approval_node, to_node=orchestrator_node, route="revision"),
        Edge(from_node=approval_node, to_node=final_output_node, route="approved"),
    ]
)

app = App(
    root_agent=edu_workflow,
    name="app",
)
