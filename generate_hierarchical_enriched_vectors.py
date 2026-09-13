#!/usr/bin/env python3
"""
Generate fresh hierarchical vectors combining enriched metadata + structure.

This script reads inventory_api_aspects_final_refined.json and creates:
- 78 parent vectors with enriched_content (canonical + keywords + user_exits)
- ~240 child vectors for each aspect with rich descriptions
- Output: inventory_api_vectors_hierarchical_enriched_final.json (~320 vectors)

Ready for embedding with Gemini model.
"""

import json
from pathlib import Path
from collections import defaultdict

print("\n" + "="*130)
print("GENERATING HIERARCHICAL ENRICHED VECTORS")
print("="*130)

# Load source data
source_file = Path("inventory_api_aspects_final_refined.json")
with open(source_file, 'r', encoding='utf-8') as f:
    source_data = json.load(f)

apis = source_data['apis']
print(f"\nLoaded {len(apis)} APIs from {source_file}")

# Prepare output structure
vectors_data = {
    "metadata": {
        "phase": "hierarchical_enriched_final",
        "generation_date": "2026-09-13",
        "total_apis": len(apis),
        "enrichment_applied": True,
        "hierarchical_structure": True,
        "description": "Clean slate: 78 enriched parent vectors + ~240 child aspect vectors"
    },
    "vectors": []
}

vector_count = 0
parent_count = 0
child_count = 0
apis_with_errors = []

# Generate vectors for each API
for api_name in sorted(apis.keys()):
    api_info = apis[api_name]
    aspects = api_info.get('aspects', {})

    # Extract metadata for all vectors
    canonical_description = ""
    if 'canonical' in aspects:
        canonical_description = aspects['canonical'].get('content', '')

    keywords_str = api_info.get('keywords', '')
    keywords_list = keywords_str.split() if keywords_str else []

    # Extract user exits
    user_exits_names = []
    user_exits_detailed = []
    if 'user_exits' in aspects:
        ue_data = aspects['user_exits']
        user_exits_names = ue_data.get('applicable_exits', [])
        user_exits_detailed = ue_data.get('detailed_ues', [])

    workstream = api_info.get('workstream', 'Inventory Management')
    confidence = api_info.get('confidence', 0.95)
    source = "phase_1b_enriched_with_ues"

    try:
        # ===== PARENT VECTOR =====
        # Create enriched_content: canonical + keywords + user_exit names + descriptions
        parent_enriched_parts = []

        if canonical_description:
            parent_enriched_parts.append(canonical_description)

        if keywords_list:
            keywords_text = "Keywords: " + " ".join(keywords_list)
            parent_enriched_parts.append(keywords_text)

        if user_exits_names:
            ue_names_text = "User Exits: " + ", ".join(user_exits_names)
            parent_enriched_parts.append(ue_names_text)

            # Add UE names to parent (full descriptions in user_exits child vector)
            ue_names_only = "User Exit Implementations: " + ", ".join(user_exits_names)
            parent_enriched_parts.append(ue_names_only)

        parent_enriched_content = "\n\n".join(parent_enriched_parts)

        parent_vector = {
            "id": f"inv-{api_name}-parent",
            "api_name": api_name,
            "is_parent": True,
            "parent_id": None,
            "aspect": None,
            "enriched_content": parent_enriched_content,
            "canonical_description": canonical_description,
            "impact_keywords": keywords_list,
            "user_exits": user_exits_names,
            "workstream": workstream,
            "confidence": confidence,
            "source": source,
            "layer": "stable",
            "retrieval_task": "API_DOCUMENTATION",
            "aspects_available": list(aspects.keys()),
            "aspect_count": len(aspects)
        }

        vectors_data["vectors"].append(parent_vector)
        parent_count += 1
        vector_count += 1

        # ===== CHILD VECTORS (one per aspect) =====

        # 1. Canonical aspect child (enriched with keywords + UEs)
        if 'canonical' in aspects and canonical_description:
            canonical_enriched = canonical_description
            if keywords_list:
                canonical_enriched += "\n\nKeywords: " + " ".join(keywords_list)
            if user_exits_names:
                canonical_enriched += "\n\nExtensible via user exits: " + ", ".join(user_exits_names)

            canonical_child = {
                "id": f"inv-{api_name}-canonical",
                "api_name": api_name,
                "is_parent": False,
                "parent_id": f"inv-{api_name}-parent",
                "aspect": "canonical",
                "enriched_content": canonical_enriched,
                "canonical_description": canonical_description,
                "impact_keywords": keywords_list,
                "user_exits": user_exits_names,
                "workstream": workstream,
                "confidence": confidence,
                "source": source,
                "layer": "stable",
                "retrieval_task": "API_DOCUMENTATION"
            }
            vectors_data["vectors"].append(canonical_child)
            child_count += 1
            vector_count += 1

        # 2. Method Signature aspect
        if 'method_signature' in aspects:
            method_sig_data = aspects['method_signature']
            method_sig_content = method_sig_data.get('content', '')

            if method_sig_content:
                # Enrich with parameter info if available
                method_enriched = method_sig_content
                if 'parameters' in method_sig_data:
                    params = method_sig_data['parameters']
                    if params:
                        param_strs = [f"{p.get('name', '')}: {p.get('description', '')[:80]}" for p in params if isinstance(params, list)]
                        if param_strs:
                            method_enriched += "\n\nParameters: " + " | ".join(param_strs[:3])

                method_child = {
                    "id": f"inv-{api_name}-method_signature",
                    "api_name": api_name,
                    "is_parent": False,
                    "parent_id": f"inv-{api_name}-parent",
                    "aspect": "method_signature",
                    "enriched_content": method_enriched,
                    "canonical_description": canonical_description,
                    "impact_keywords": keywords_list,
                    "workstream": workstream,
                    "confidence": confidence,
                    "source": source,
                    "layer": "stable",
                    "retrieval_task": "API_DOCUMENTATION"
                }
                vectors_data["vectors"].append(method_child)
                child_count += 1
                vector_count += 1

        # 3. Pre-Conditions aspect
        if 'pre_conditions' in aspects:
            pre_cond_data = aspects['pre_conditions']
            pre_cond_content = pre_cond_data.get('content', '')

            if pre_cond_content:
                pre_child = {
                    "id": f"inv-{api_name}-pre_conditions",
                    "api_name": api_name,
                    "is_parent": False,
                    "parent_id": f"inv-{api_name}-parent",
                    "aspect": "pre_conditions",
                    "enriched_content": f"Prerequisites: {pre_cond_content}",
                    "canonical_description": canonical_description,
                    "impact_keywords": keywords_list,
                    "workstream": workstream,
                    "confidence": confidence,
                    "source": source,
                    "layer": "stable",
                    "retrieval_task": "API_DOCUMENTATION"
                }
                vectors_data["vectors"].append(pre_child)
                child_count += 1
                vector_count += 1

        # 4. Post-Conditions aspect
        if 'post_conditions' in aspects:
            post_cond_data = aspects['post_conditions']
            post_cond_content = post_cond_data.get('content', '')

            if post_cond_content:
                post_child = {
                    "id": f"inv-{api_name}-post_conditions",
                    "api_name": api_name,
                    "is_parent": False,
                    "parent_id": f"inv-{api_name}-parent",
                    "aspect": "post_conditions",
                    "enriched_content": f"Outcomes/Guarantees: {post_cond_content}",
                    "canonical_description": canonical_description,
                    "impact_keywords": keywords_list,
                    "workstream": workstream,
                    "confidence": confidence,
                    "source": source,
                    "layer": "stable",
                    "retrieval_task": "API_DOCUMENTATION"
                }
                vectors_data["vectors"].append(post_child)
                child_count += 1
                vector_count += 1

        # 5. User Exits aspect (FULL DETAILED DESCRIPTIONS)
        if 'user_exits' in aspects and user_exits_detailed:
            ue_enriched_parts = []
            ue_enriched_parts.append("User Exit Details:")

            for ue in user_exits_detailed:  # ALL UEs, no limit
                ue_name = ue.get('name', '')
                ue_desc = ue.get('description', '')
                ue_sig = ue.get('method_signature', '')
                ue_precond = ue.get('preconditions', '')
                ue_postcond = ue.get('postconditions', '')
                ue_params = ue.get('parameters', '')

                ue_text = f"\n{ue_name}:"
                if ue_desc:
                    ue_text += f"\n  Description: {ue_desc}"
                if ue_sig:
                    ue_text += f"\n  Signature: {ue_sig}"
                if ue_precond:
                    ue_text += f"\n  Prerequisites: {ue_precond}"
                if ue_postcond:
                    ue_text += f"\n  Post-conditions: {ue_postcond}"
                if ue_params:
                    ue_text += f"\n  Parameters: {ue_params}"

                ue_enriched_parts.append(ue_text)

            ue_child = {
                "id": f"inv-{api_name}-user_exits",
                "api_name": api_name,
                "is_parent": False,
                "parent_id": f"inv-{api_name}-parent",
                "aspect": "user_exits",
                "enriched_content": "\n".join(ue_enriched_parts),
                "canonical_description": canonical_description,
                "impact_keywords": keywords_list,
                "user_exits": user_exits_names,
                "workstream": workstream,
                "confidence": confidence,
                "source": source,
                "layer": "stable",
                "retrieval_task": "API_DOCUMENTATION"
            }
            vectors_data["vectors"].append(ue_child)
            child_count += 1
            vector_count += 1

        # 6. Events Raised aspect (FULL DETAILED DESCRIPTIONS)
        if 'events_raised' in aspects:
            events_data = aspects['events_raised']
            # Use detailed_events if available, fall back to raised_events
            events_list = events_data.get('detailed_events', [])
            if not events_list:
                # Fallback: convert raised_events names into event objects
                raised_events = events_data.get('raised_events', [])
                events_list = [{'name': e} for e in raised_events] if raised_events else []

            if events_list:
                events_text_parts = ["Events Published by this API:"]

                for event in events_list:  # ALL events, no limit
                    event_name = event.get('name', '') if isinstance(event, dict) else str(event)
                    event_desc = event.get('description', '') if isinstance(event, dict) else ''
                    event_key_data = event.get('key_data_link', '') if isinstance(event, dict) else ''
                    event_data_link = event.get('data_published_link', '') if isinstance(event, dict) else ''

                    if event_name:
                        event_line = f"\n{event_name}:"
                        if event_desc:
                            event_line += f"\n  Description: {event_desc}"
                        if event_key_data:
                            event_line += f"\n  Key Data: {event_key_data}"
                        if event_data_link:
                            event_line += f"\n  Data Published: {event_data_link}"
                        events_text_parts.append(event_line)

                if len(events_text_parts) > 1:
                    events_child = {
                        "id": f"inv-{api_name}-events_raised",
                        "api_name": api_name,
                        "is_parent": False,
                        "parent_id": f"inv-{api_name}-parent",
                        "aspect": "events_raised",
                        "enriched_content": "\n".join(events_text_parts),
                        "canonical_description": canonical_description,
                        "impact_keywords": keywords_list,
                        "workstream": workstream,
                        "confidence": confidence,
                        "source": source,
                        "layer": "stable",
                        "retrieval_task": "API_DOCUMENTATION"
                    }
                    vectors_data["vectors"].append(events_child)
                    child_count += 1
                    vector_count += 1

    except Exception as e:
        print(f"  [ERROR] {api_name}: {e}")
        apis_with_errors.append((api_name, str(e)))

# Save output
output_file = Path("inventory_api_vectors_hierarchical_enriched_final.json")
with open(output_file, 'w', encoding='utf-8') as f:
    json.dump(vectors_data, f, indent=2, ensure_ascii=False)

print("\n" + "="*130)
print("GENERATION COMPLETE")
print("="*130)

print(f"\nStatistics:")
print(f"  Total vectors generated: {vector_count}")
print(f"    - Parent vectors: {parent_count}")
print(f"    - Child vectors: {child_count}")
print(f"  Output file: {output_file}")
print(f"  File size: {output_file.stat().st_size / 1024 / 1024:.2f} MB")

if apis_with_errors:
    print(f"\n[WARNING] Errors processing {len(apis_with_errors)} APIs:")
    for api_name, error in apis_with_errors[:5]:
        print(f"    - {api_name}: {error}")

print(f"\n" + "="*130)
print("NEXT STEPS")
print("="*130)
print("""
1. Verify output file: inventory_api_vectors_hierarchical_enriched_final.json

2. Delete old vectors from Pinecone:
   - Delete all vectors from tastemaker-bot namespace
   - Delete all vectors from __default__ namespace

3. Run embedding script:
   - python embed_and_upsert_vectors.py
   - This will embed all ~320 vectors with Gemini
   - Upsert to Pinecone (tastemaker-bot namespace only)

4. Validate in Pinecone:
   - Verify 78 parents + ~240 children = ~320 total
   - Verify parent-child relationships via parent_id
   - Test queries with retrieve_skills_tool
""")

print("="*130)
