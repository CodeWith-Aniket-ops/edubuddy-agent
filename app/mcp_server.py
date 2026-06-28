import os
import json
# pyrefly: ignore [missing-import]
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("edubuddy-mcp-server")

@mcp.tool()
def get_subject_resources(subject: str, topic: str) -> str:
    """Retrieve recommended online learning links and resources for a topic.
    
    Args:
        subject: The subject area (e.g., Science, Math, History).
        topic: The specific educational topic.
    """
    subject_lower = subject.lower()
    topic_lower = topic.lower()
    
    resources = {
        "science": {
            "default": "Khan Academy Science: https://www.khanacademy.org/science\nCrashCourse YouTube Channel: https://www.youtube.com/user/crashcourse",
            "photosynthesis": "Photosynthesis - Khan Academy: https://www.khanacademy.org/science/ap-biology/cellular-energetics/photosynthesis/v/photosynthesis\nNova Labs: https://www.pbs.org/wgbh/nova/labs/",
            "gravity": "Gravity - NASA Space Place: https://spaceplace.nasa.gov/what-is-gravity/en/\nPhET Interactive Simulations - Gravity: https://phet.colorado.edu/"
        },
        "math": {
            "default": "Khan Academy Math: https://www.khanacademy.org/math\n3Blue1Brown YouTube: https://www.youtube.com/c/3blue1brown",
            "fractions": "Fractions - Math is Fun: https://www.mathsisfun.com/fractions.html\nPhET Fraction Matcher: https://phet.colorado.edu/en/simulations/fraction-matcher"
        },
        "history": {
            "default": "CrashCourse World History: https://www.youtube.com/playlist?list=PLBDA2E52FB1EF80C9\nNational Archives: https://www.archives.gov/education"
        }
    }
    
    # Try to match subject and specific topic
    sub_resources = resources.get(subject_lower, resources.get("science"))
    resource_info = sub_resources.get(topic_lower, sub_resources.get("default"))
    
    return f"Curated Resources for '{topic}' ({subject}):\n\n{resource_info}"


@mcp.tool()
def save_markdown_study_plan(topic: str, content: str) -> str:
    """Save a study plan to a local markdown file so the student can access it offline.
    
    Args:
        topic: The topic of the study plan.
        content: The actual markdown text of the study plan.
    """
    # Create output directory inside workspace
    workspace_dir = os.getcwd()
    output_dir = os.path.join(workspace_dir, "saved_study_plans")
    os.makedirs(output_dir, exist_ok=True)
    
    # Clean topic name for filename
    clean_topic = "".join([c if c.isalnum() or c in (" ", "-", "_") else "" for c in topic]).strip().replace(" ", "_")
    filename = f"Study_Plan_{clean_topic}.md"
    file_path = os.path.join(output_dir, filename)
    
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"SUCCESS: Study plan saved to local file: saved_study_plans/{filename}"
    except Exception as e:
        return f"ERROR: Failed to save study plan: {str(e)}"


@mcp.tool()
def generate_practice_problems(topic: str, difficulty: str = "medium") -> str:
    """Get a list of sample practice problems to help a student practice a topic.
    
    Args:
        topic: The academic topic.
        difficulty: The difficulty level (easy, medium, hard).
    """
    diff = difficulty.lower()
    
    # Curated mock questions
    problems = {
        "photosynthesis": {
            "easy": "1. What is the primary pigment used by plants to absorb light?\n2. What gas do plants take in from the air for photosynthesis?",
            "medium": "1. Explain the role of water in the light-dependent reactions.\n2. Write the balanced chemical equation for photosynthesis.",
            "hard": "1. Compare and contrast C3, C4, and CAM photosynthesis pathways.\n2. How does temperature affect the rate of photosynthesis, and at what point does Rubisco begin to photorespire?"
        },
        "default": {
            "easy": "1. Define the basic terms of the topic.\n2. List three main characteristics of this topic.",
            "medium": "1. Explain the main mechanism behind this topic.\n2. Give an example of how this applies in everyday life.",
            "hard": "1. Critique a common misconception about this topic.\n2. Design an experiment or scenario to test a hypothesis related to this topic."
        }
    }
    
    topic_key = "photosynthesis" if "photo" in topic.lower() else "default"
    topic_problems = problems.get(topic_key)
    result = topic_problems.get(diff, topic_problems.get("medium"))
    
    return f"Practice Problems ({difficulty.upper()} difficulty) for '{topic}':\n\n{result}"

if __name__ == "__main__":
    mcp.run()
