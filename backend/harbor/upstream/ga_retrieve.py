"""Adapted from retrieve.py, Generative Agents @ fe05a71 (Apache-2.0).
Copyright 2023 Joon Sung Park. Author Joon Sung Park (joonspk@stanford.edu).
See frontend-3d/public/credits/harbor/{smallville.txt,sources.json}.

Local changes: extract the ranking core, supply an offline vectorizer, support
the recency-order ablation, return scores instead of mutating the store. Only
the caller owns eligibility, top-k, and access reinforcement.
"""
from ...memory_store import _cosine as cos_sim, tokenize as get_embedding


def normalize_dict_floats(d, target_min, target_max):
  min_val = min(val for val in d.values())
  max_val = max(val for val in d.values())
  range_val = max_val - min_val

  if range_val == 0:
    for key, val in d.items():
      d[key] = (target_max - target_min)/2
  else:
    for key, val in d.items():
      d[key] = ((val - min_val) * (target_max - target_min)
                / range_val + target_min)
  return d


def top_highest_x_values(d, x):
  top_v = dict(sorted(d.items(),
                      key=lambda item: item[1],
                      reverse=True)[:x])
  return top_v


def extract_recency(persona, nodes):
  recency_vals = [persona.scratch.recency_decay ** i
                  for i in range(1, len(nodes) + 1)]

  recency_out = dict()
  for count, node in enumerate(nodes):
    recency_out[node.node_id] = recency_vals[count]

  return recency_out


def extract_importance(persona, nodes):
  importance_out = dict()
  for count, node in enumerate(nodes):
    importance_out[node.node_id] = node.poignancy

  return importance_out


def extract_relevance(persona, nodes, focal_pt):
  focal_embedding = get_embedding(focal_pt)

  relevance_out = dict()
  for count, node in enumerate(nodes):
    node_embedding = persona.a_mem.embeddings[node.embedding_key]
    relevance_out[node.node_id] = cos_sim(node_embedding, focal_embedding)

  return relevance_out


def new_retrieve(persona, focal_points, *, newest_first=False):
  retrieved = dict()
  for focal_pt in focal_points:
    # Only permission-checked events and thoughts enter this adapter.
    nodes = [[i.last_accessed, i]
             for i in persona.a_mem.seq_event + persona.a_mem.seq_thought]
    if not nodes:
      retrieved[focal_pt] = {}
      continue
    nodes = sorted(nodes, key=lambda x: x[0], reverse=newest_first)
    nodes = [i for created, i in nodes]

    # Calculating the component dictionaries and normalizing them.
    recency_out = extract_recency(persona, nodes)
    recency_out = normalize_dict_floats(recency_out, 0, 1)
    importance_out = extract_importance(persona, nodes)
    importance_out = normalize_dict_floats(importance_out, 0, 1)
    relevance_out = extract_relevance(persona, nodes, focal_pt)
    relevance_out = normalize_dict_floats(relevance_out, 0, 1)
    gw = [0.5, 3, 2]
    master_out = dict()
    for key in recency_out.keys():
      master_out[key] = (persona.scratch.recency_w*recency_out[key]*gw[0]
                     + persona.scratch.relevance_w*relevance_out[key]*gw[1]
                     + persona.scratch.importance_w*importance_out[key]*gw[2])
    scores = top_highest_x_values(master_out, len(nodes))
    retrieved[focal_pt] = {
        k: (v, recency_out[k], relevance_out[k], importance_out[k])
        for k, v in scores.items()
    }
  return retrieved
