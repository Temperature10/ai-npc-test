"""Adapted from reflect.py, Generative Agents @ fe05a71 (Apache-2.0).
Copyright 2023 Joon Sung Park. Source IDs and license in frontend-3d/public/credits/harbor/.
The local evidence proposer replaces run_gpt_prompt_insight_and_guidance.
Reject missing, negative, duplicate and out-of-range evidence instead of making up a node.
"""


def generate_insights_and_evidence(nodes, propose):
  statements = ""
  for count, node in enumerate(nodes):
    statements += f'{str(count)}. {node.embedding_key}\n'
  ret = propose(statements)
  for thought, evi_raw in ret.items():
    if (not isinstance(thought, str) or not thought.strip() or not isinstance(evi_raw, list)
        or any(type(i) is not int or not 0 <= i < len(nodes) for i in evi_raw)
        or len(set(evi_raw)) < 2 or len(set(evi_raw)) != len(evi_raw)):
      return {}
    evidence_node_id = [nodes[i].node_id for i in evi_raw]
    ret[thought] = evidence_node_id
  return ret


def reflection_trigger(persona):
  if (persona.scratch.importance_trigger_curr <= 0 and
      [] != persona.a_mem.seq_event + persona.a_mem.seq_thought):
    return True
  return False


def reset_reflection_counter(persona):
  persona_imt_max = persona.scratch.importance_trigger_max
  persona.scratch.importance_trigger_curr = persona_imt_max
  persona.scratch.importance_ele_n = 0
