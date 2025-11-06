#!/usr/bin/env python3
"""
Memory Initialization Utility

This script initializes agent memories from their backstory descriptions.
It processes the 'learned', 'innate', 'currently', and 'lifestyle' fields
from scratch.json and creates memory nodes in the associative memory files.

Usage:
    python initialize_memory.py <persona_folder>
    python initialize_memory.py --all  # Initialize all personas in storage

Author: AI Assistant
"""

import json
import os
import sys
import datetime
import argparse
from pathlib import Path

# Add parent directories to path for imports
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from persona.prompt_template.gpt_structure import get_embedding
from persona.prompt_template.run_gpt_prompt import run_gpt_prompt_generate_action_event_triple

def parse_backstory_text(text, delimiter=";"):
    """Parse backstory text into individual memory statements."""
    if not text:
        return []
    
    # Try semicolon delimiter first
    statements = [s.strip() for s in text.split(delimiter) if s.strip()]
    
    # If no semicolons, try splitting by sentences
    if len(statements) == 1 and delimiter == ";":
        # Split by periods, but be careful about abbreviations
        statements = []
        sentences = text.split(".")
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence and len(sentence) > 10:  # Filter out very short fragments
                statements.append(sentence)
    
    return statements

def generate_action_event_triple(description, persona_name):
    """Generate (subject, predicate, object) triple for a memory description."""
    try:
        # Try to use existing GPT function if available
        result = run_gpt_prompt_generate_action_event_triple(description, persona_name)
        if result and len(result) >= 3:
            return result[0], result[1], result[2]
    except:
        pass
    
    # Fallback: Simple rule-based approach
    # Default subject is the persona
    subject = persona_name
    
    # Look for common patterns
    desc_lower = description.lower()
    persona_lower = persona_name.lower()
    
    if "is" in desc_lower:
        if persona_lower in desc_lower:
            # "Maria is a bomb squad member" -> (Maria, is, bomb squad member)
            parts = description.split(" is ", 1)
            if len(parts) == 2:
                predicate = "is"
                obj = parts[1].strip()
                return subject, predicate, obj
        else:
            # General "X is Y" statement
            parts = description.split(" is ", 1)
            if len(parts) == 2:
                subject = parts[0].strip()
                predicate = "is"
                obj = parts[1].strip()
                return subject, predicate, obj
    
    if "works" in desc_lower:
        predicate = "works"
        # Try to extract object after "works"
        if "works at" in desc_lower:
            obj = description.split("works at", 1)[-1].strip()
        elif "works as" in desc_lower:
            obj = description.split("works as", 1)[-1].strip()
        else:
            obj = "professionally"
        return subject, predicate, obj
    
    if "lives" in desc_lower or "goes to bed" in desc_lower or "wakes up" in desc_lower:
        predicate = "has lifestyle"
        obj = description
        return subject, predicate, obj
    
    # Default case
    predicate = "knows"
    obj = description
    return subject, predicate, obj

def create_memory_node(node_id, node_count, type_count, node_type, depth, created, s, p, o, description, embedding, poignancy=5, keywords=None, filling=None):
    """Create a memory node dictionary."""
    if keywords is None:
        keywords = [s.lower(), o.lower()]
    
    return {
        "node_id": node_id,
        "node_count": node_count,
        "type_count": type_count,
        "type": node_type,
        "depth": depth,
        "created": created.strftime('%Y-%m-%d %H:%M:%S'),
        "expiration": None,
        "subject": s,
        "predicate": p,
        "object": o,
        "description": description,
        "embedding_key": description,
        "poignancy": poignancy,
        "keywords": keywords,
        "filling": filling
    }

def initialize_persona_memory(persona_folder):
    """Initialize memory for a single persona from their backstory."""
    print(f"Initializing memory for persona in: {persona_folder}")
    
    # Load scratch.json
    scratch_path = os.path.join(persona_folder, "bootstrap_memory", "scratch.json")
    if not os.path.exists(scratch_path):
        print(f"Error: scratch.json not found at {scratch_path}")
        return False
    
    with open(scratch_path, 'r') as f:
        scratch_data = json.load(f)
    
    persona_name = scratch_data.get("name", "Unknown")
    print(f"Processing persona: {persona_name}")
    
    # Collect backstory text from different fields
    backstory_fields = {
        "learned": scratch_data.get("learned", ""),
        "innate": f"{persona_name} is {scratch_data.get('innate', '')}" if scratch_data.get('innate') else "",
        "currently": scratch_data.get("currently", ""),
        "lifestyle": scratch_data.get("lifestyle", "")
    }
    
    # Parse all backstory statements
    all_statements = []
    for field_name, text in backstory_fields.items():
        if text:
            statements = parse_backstory_text(text)
            for stmt in statements:
                all_statements.append((field_name, stmt))
    
    if not all_statements:
        print(f"Warning: No backstory statements found for {persona_name}")
        return False
    
    print(f"Found {len(all_statements)} backstory statements")
    
    # Create memory nodes
    nodes = {}
    embeddings = {}
    kw_strength = {}
    created_time = datetime.datetime(2023, 2, 13, 0, 0, 0)  # Default creation time
    
    for i, (field_name, statement) in enumerate(all_statements):
        node_count = i + 1
        node_id = f"node_{node_count}"
        
        # Generate subject-predicate-object triple
        s, p, o = generate_action_event_triple(statement, persona_name)
        
        # Generate embedding
        try:
            embedding = get_embedding(statement)
        except Exception as e:
            print(f"Warning: Could not generate embedding for '{statement}': {e}")
            # Create a simple fallback embedding
            embedding = [0.0] * 1536  # OpenAI embedding dimension
        
        # Create keywords
        keywords = [s.lower(), p.lower(), o.lower()]
        keywords = [kw for kw in keywords if kw and kw != ""]
        
        # Create memory node
        node = create_memory_node(
            node_id=node_id,
            node_count=node_count,
            type_count=node_count,
            node_type="event",  # Backstory memories are events
            depth=0,
            created=created_time,
            s=s,
            p=p,
            o=o,
            description=statement,
            embedding=embedding,
            keywords=keywords
        )
        
        nodes[node_id] = node
        embeddings[statement] = embedding
        
        # Update keyword strength
        for kw in keywords:
            kw_strength[kw] = kw_strength.get(kw, 0) + 1
        
        print(f"  Created memory: {s} {p} {o}")
    
    # Save to files
    memory_dir = os.path.join(persona_folder, "bootstrap_memory", "associative_memory")
    os.makedirs(memory_dir, exist_ok=True)
    
    # Save nodes.json
    nodes_path = os.path.join(memory_dir, "nodes.json")
    with open(nodes_path, 'w') as f:
        json.dump(nodes, f, indent=2)
    
    # Save embeddings.json
    embeddings_path = os.path.join(memory_dir, "embeddings.json")
    with open(embeddings_path, 'w') as f:
        json.dump(embeddings, f, indent=2)
    
    # Save kw_strength.json
    kw_strength_path = os.path.join(memory_dir, "kw_strength.json")
    kw_strength_data = {
        "kw_strength_event": kw_strength,
        "kw_strength_thought": {}
    }
    with open(kw_strength_path, 'w') as f:
        json.dump(kw_strength_data, f, indent=2)
    
    print(f"Successfully initialized memory for {persona_name} with {len(nodes)} memories")
    return True

def find_all_personas(base_dir):
    """Find all persona directories in storage."""
    personas = []
    storage_path = Path(base_dir)
    
    # Look for persona directories
    for scenario_dir in storage_path.iterdir():
        if scenario_dir.is_dir():
            personas_dir = scenario_dir / "personas"
            if personas_dir.exists():
                for persona_dir in personas_dir.iterdir():
                    if persona_dir.is_dir():
                        scratch_file = persona_dir / "bootstrap_memory" / "scratch.json"
                        if scratch_file.exists():
                            personas.append(str(persona_dir))
    
    return personas

def main():
    parser = argparse.ArgumentParser(description="Initialize agent memories from backstory")
    parser.add_argument("path", nargs="?", help="Path to persona folder or --all for all personas")
    parser.add_argument("--all", action="store_true", help="Initialize all personas in storage")
    parser.add_argument("--storage-dir", default="environment/frontend_server/storage", 
                       help="Base storage directory")
    
    args = parser.parse_args()
    
    if args.all:
        # Find all personas in storage
        storage_dir = os.path.join(os.path.dirname(__file__), "..", "..", "..", args.storage_dir)
        personas = find_all_personas(storage_dir)
        
        if not personas:
            print(f"No personas found in {storage_dir}")
            return
        
        print(f"Found {len(personas)} personas to initialize")
        success_count = 0
        
        for persona_folder in personas:
            try:
                if initialize_persona_memory(persona_folder):
                    success_count += 1
            except Exception as e:
                print(f"Error initializing {persona_folder}: {e}")
        
        print(f"\nCompleted: {success_count}/{len(personas)} personas initialized successfully")
    
    elif args.path:
        # Initialize single persona
        if not os.path.exists(args.path):
            print(f"Error: Path does not exist: {args.path}")
            return
        
        try:
            initialize_persona_memory(args.path)
        except Exception as e:
            print(f"Error: {e}")
    
    else:
        parser.print_help()

if __name__ == "__main__":
    main()


