# Mood-Aware Activity Recommendation System
## Updated Project Requirements, Architecture & Implementation Plan

- **Project direction:** Conversational, mood-aware activity recommendation system
- **Core technology:** Local LLM + embedding-based vector similarity
- **Deployment:** Docker
- **Database:** SQLite + sqlite-vec
- **Recommendation output:** Two personalized activity recommendations with explanations

---

# 1. Project Overview

The application is a conversational activity recommendation system that helps users decide what to do based on their current emotional state, energy level, budget, available time, and personal preferences.

Instead of presenting users with a conventional task list or requiring them to browse through activities, the application uses a friendly animated character as the primary conversational interface.

Users describe how they are feeling and what they need. The system processes this information, represents their needs as a vector embedding, compares that representation against embedded activity records, and identifies the two most suitable activities.

The character then presents the recommendations and explains why each activity is a good match.

The application is not intended to be a generic chatbot. Its primary value is its specialized activity database, similarity-based recommendation mechanism, and ability to compare a user's current circumstances against the benefits and requirements of available activities.

## 1.1 Primary Objective

Build a working prototype that demonstrates how a local LLM and vector database can work together to provide personalized, context-aware recommendations.

The system must:

- Accept natural-language descriptions of a user's current situation.
- Extract relevant information from the conversation.
- Convert the user's needs into an embedding.
- Retrieve activities using vector similarity.
- Compare the user's needs against activity characteristics and benefits.
- Return the two strongest recommendations.
- Explain why each recommendation was selected.
- Provide traceability to the activity records used in the recommendation.

## 1.2 Core User Experience

A user should be able to open the application and start talking to the character immediately.

Example:

"I'm exhausted, have around $15 to spend, and don't really want to interact with people. I want to do something that makes me feel like I accomplished something."

The application interprets this as a combination of:

- Low energy.
- Limited budget.
- Low preference for social interaction.
- Desire for accomplishment.
- Need for an activity that is manageable in the current situation.

It then retrieves and compares matching activities before presenting its recommendations.

---

# 2. Updated Technical Decisions

The following decisions define the prototype stack.

| Component | Selected technology | Responsibility |
|---|---|---|
| Frontend | Existing chat interface | User interaction and character display |
| Backend | Python + FastAPI | Application logic and orchestration |
| LLM | Local Ollama model in Docker | Conversation, extraction, and explanations |
| Embeddings | Local embedding model through Ollama | Convert user needs and activities into vectors |
| Database | SQLite | Store activities, conversations, preferences, and feedback |
| Vector search | sqlite-vec | Store and compare embeddings |
| Deployment | Docker / Docker Compose | Run application services |

### Important architecture decision

The application will use a local model rather than a hosted LLM API.

Both text generation and embedding generation should run through the locally hosted model infrastructure.

This avoids depending on external LLM APIs for the application's core functionality.

The LLM and embedding model have separate responsibilities:

- **LLM:** Understands the conversation, extracts structured requirements, and explains recommendations.
- **Embedding model:** Converts user requirements and activity descriptions into numerical vectors.
- **Vector database:** Compares those vectors and retrieves similar activities.

The LLM does not independently decide which activities are best. It receives the retrieved candidates and explains the results.

---

# 3. Activity Records as the Knowledge Base

Structured activity records describe what each activity involves, its expected benefits, the moods and goals it suits, energy and social requirements, estimated cost and duration, and setting. Each record is embedded and stored with its activity ID. The retrieved records provide the context and traceability for the recommendation explanations.

---

# 4. Activity Database Design

The application will begin with a small curated activity dataset.

A prototype containing approximately 20–40 activities is a reasonable starting point. The dataset can expand as the recommendation system develops.

Each activity should be represented as a structured record.

## 4.1 Activity Record Structure

Example activity:

### ACT-001: Solo Café Work Session

| Attribute | Value |
|---|---|
| Activity ID | ACT-001 |
| Name | Solo Café Work Session |
| Description | Visit a café and complete a small personal task |
| Category | Productivity |
| Benefits | Accomplishment, environmental change, light stimulation |
| Energy requirement | Low |
| Social interaction | Low |
| Minimum cost | $5 |
| Maximum cost | $12 |
| Estimated duration | 30–60 minutes |
| Environment | Indoor |
| Suitable moods | Unmotivated, restless, overwhelmed |
| Suitable goals | Productivity, accomplishment, routine |

### Additional examples

**ACT-002: Mini Creative Project**

- Category: Creativity
- Benefits: Self-expression, accomplishment, mental stimulation.
- Energy: Low.
- Cost: Free.
- Duration: 20–30 minutes.
- Social interaction: None.

**ACT-003: Short Walk**

- Category: Movement.
- Benefits: Change of environment, movement, mental break.
- Energy: Low to moderate.
- Cost: Free.
- Duration: 10–20 minutes.
- Social interaction: Optional.

**ACT-004: Puzzle Challenge**

- Category: Cognitive stimulation.
- Benefits: Problem-solving, engagement, sense of progress.
- Energy: Low.
- Cost: Free.
- Duration: 10–20 minutes.
- Social interaction: None.

These are illustrative records, not fixed requirements for the final dataset.

## 4.2 Recommended SQLite Schema

### Activities table

Stores the structured information associated with each activity.

| Column | Type | Description |
|---|---|---|
| activity_id | TEXT | Unique activity identifier |
| name | TEXT | Activity name |
| description | TEXT | Activity description |
| category | TEXT | Activity category |
| benefits | TEXT | List of expected benefits |
| suitable_moods | TEXT | Associated mood tags |
| suitable_goals | TEXT | Associated goals |
| energy_level | TEXT | Required energy |
| social_level | TEXT | Required social interaction |
| min_cost | REAL | Minimum estimated cost |
| max_cost | REAL | Maximum estimated cost |
| duration_min | INTEGER | Minimum duration |
| duration_max | INTEGER | Maximum duration |
| environment | TEXT | Indoor, outdoor, either |
| embedding_text | TEXT | Text used to generate the activity embedding |

### User sessions table

Stores temporary information associated with a conversation.

| Column | Type | Description |
|---|---|---|
| session_id | TEXT | Unique session identifier |
| created_at | TEXT | Session creation timestamp |
| current_mood | TEXT | Extracted mood |
| energy_level | TEXT | Extracted energy |
| budget | REAL | Available budget |
| available_time | INTEGER | Available minutes |
| social_preference | TEXT | Preferred social interaction |
| desired_benefits | TEXT | Desired outcomes |

### Recommendation feedback table

Stores user feedback about recommendations.

| Column | Type | Description |
|---|---|---|
| feedback_id | INTEGER | Unique feedback identifier |
| session_id | TEXT | Associated session |
| activity_id | TEXT | Recommended activity |
| feedback | TEXT | User response |
| created_at | TEXT | Feedback timestamp |

The prototype can use JSON strings for fields such as benefits and mood tags to keep the initial implementation simple.

---

# 5. Vector Similarity Architecture

Vector similarity is the central retrieval mechanism.

The system will represent both user needs and activities as numerical vectors.

These vectors are generated using the same embedding model so that they can be compared meaningfully.

## 5.1 Activity Embeddings

Each activity should have an embedding generated from a combined text representation.

Example:

**Activity embedding input:**

"Solo café work session. A low-energy productivity activity involving visiting a café and completing a small personal task. Benefits include accomplishment, environmental change, light stimulation, and establishing routine. Suitable for someone who feels unmotivated, overwhelmed, or restless and prefers limited social interaction."

This representation combines the activity's description, benefits, and relevant attributes.

The embedding model converts this text into a numerical vector.

The vector is stored in sqlite-vec and associated with the activity ID.

Each activity should only need to be embedded when it is created or meaningfully updated. It should not be re-embedded for every user request.

## 5.2 User Requirement Embeddings

The user's message is processed by the local LLM to identify relevant requirements.

Example user input:

"I'm tired, have $15, and want to feel productive without having to socialize."

The LLM extracts:

- Mood: Tired.
- Energy: Low.
- Budget: $15.
- Social preference: Minimal.
- Desired benefit: Accomplishment.
- Goal: Productivity.

The application constructs a combined text representation:

"User currently feels tired and has low energy. They have a budget of $15, prefer minimal social interaction, and want an activity that provides a sense of accomplishment and productivity."

The embedding model converts this representation into a vector.

## 5.3 Similarity Calculation

The user vector is compared against stored activity vectors.

Cosine similarity is the initial recommended comparison metric.

The cosine similarity formula is:

cosine similarity = (A · B) / (||A|| × ||B||)

Where:

- A represents the user's requirement vector.
- B represents an activity vector.
- A higher similarity score indicates that the vectors point in a more similar direction.

The system retrieves the most similar activities.

The similarity score is a retrieval signal, not proof that an activity is appropriate. Budget, energy, duration, and other constraints must still be considered.

## 5.4 Why Vector Similarity?

The application should not rely exclusively on exact word matching.

For example:

A user might say:

"I need a little win today."

An activity might describe its benefit as:

"Provides a sense of accomplishment and progress."

These phrases are different, but their underlying meaning is related.

Embedding-based vector similarity helps identify this relationship.

The objective is to compare the overall needs represented in the user's message with the benefits and characteristics represented in the activity records.

---

# 6. Retrieval and Recommendation Process

The recommendation system should use a multi-stage process.

Vector similarity retrieves candidates, while structured attributes help determine whether those candidates are actually suitable.

## Stage 1: Conversation Input

The user communicates with the character through the chat interface.

The system accepts natural-language descriptions rather than forcing users to complete a long form.

## Stage 2: Requirement Extraction

The local LLM extracts structured information from the user's message.

Example output:

{
  "mood": ["tired", "overwhelmed"],
  "energy": "low",
  "budget": 15,
  "available_time": null,
  "social_preference": "low",
  "desired_benefits": ["accomplishment"],
  "goals": ["productivity"]
}

If the user has not provided an important constraint, the system should not invent it.

The application can ask a follow-up question when a missing detail materially affects the recommendation.

## Stage 3: User Embedding Generation

The application converts the extracted user requirements into a combined text representation.

The embedding model generates a vector for the user requirements.

## Stage 4: Vector Retrieval

The system queries sqlite-vec to identify the most similar activity vectors.

For the prototype, retrieve approximately five to ten candidates rather than immediately selecting only two.

This gives the next stage room to compare alternatives.

## Stage 5: Constraint Checking

The system checks the retrieved activities against structured user requirements.

Examples:

- Exclude activities that exceed the user's maximum budget.
- Exclude activities that take longer than the available time.
- Penalize activities requiring significantly more energy than the user has.
- Penalize activities involving more social interaction than the user prefers.

Hard constraints should be distinguished from preferences.

For example, if a user says their maximum budget is $15, an activity costing $25 should not be recommended merely because its embedding similarity is high.

## Stage 6: Candidate Ranking

The system ranks the remaining candidates using a combination of:

1. Vector similarity.
2. Mood compatibility.
3. Desired benefit alignment.
4. Energy compatibility.
5. Budget suitability.
6. Social preference compatibility.
7. Duration suitability.

A possible initial scoring model:

| Component | Weight |
|---|---:|
| Vector similarity | 40% |
| Desired benefit alignment | 20% |
| Mood compatibility | 15% |
| Energy compatibility | 10% |
| Social preference | 10% |
| Duration suitability | 5% |

These weights are initial prototype values and should be evaluated using test scenarios.

Budget can be applied as a hard constraint rather than a weighted preference when the user provides a firm spending limit.

Missing or unknown information should not automatically be treated as a mismatch.

## Stage 7: Select Top Two

The system selects the two highest-ranked suitable activities.

If fewer than two activities satisfy the hard constraints, the application should explain that it found fewer than two suitable matches instead of inventing alternatives.

## Stage 8: LLM Explanation

The local LLM receives:

- The user's extracted requirements.
- The two selected activity records.
- Their relevant matching attributes.
- Their similarity and ranking information.

It generates a conversational explanation for each recommendation.

The LLM must explain the actual matching attributes and benefits. It should not fabricate benefits or claim certainty about the user's emotional state.

## Stage 9: Character Response

The character presents the recommendations in a friendly, conversational manner.

The response should include:

- Activity name.
- Estimated cost.
- Estimated duration.
- Energy requirement.
- Why the activity matches the user's needs.
- Which activity attributes influenced the recommendation.

---

# 7. Character and Conversation Design

The character is the application's main interface, not a decorative chatbot added to a recommendation engine.

It should make the interaction approachable and reduce the effort required to decide what to do.

The user will provide pictures of the robot as the visual reference. Use those pictures to create the character assets and animations for the chat interface. Confirm that the integrated character matches the supplied design before visual sign-off.

## 7.1 Character Responsibilities

The character should:

- Welcome the user.
- Encourage the user to describe their current situation.
- Ask short follow-up questions when necessary.
- Communicate recommendations naturally.
- Explain why recommendations were selected.
- Accept feedback.
- Adjust recommendations when the user's preferences change.

## 7.2 Conversation Behavior

The character should not immediately recommend an activity after every message.

It should first determine whether it has enough information to make a reasonable recommendation.

Example:

**User:** "I don't know what I want to do."

**Character:** "That's okay. Are you more tired and looking for something relaxing, or restless and looking for something to do?"

This keeps the conversation natural while collecting useful information.

## 7.3 Recommendation Response Format

Each recommendation should contain:

1. Activity title.
2. Short description.
3. Estimated cost and duration.
4. Why it matches the user.
5. Relevant activity benefits.
6. A feedback interaction.

Example:

"Since you're feeling tired but still want to accomplish something, I'd suggest a small creative project. It doesn't require much energy, costs nothing, and gives you something tangible to finish."

The reasoning should be grounded in the retrieved activity record.

---

# 8. Feedback and Future Personalization

Feedback can improve future recommendations.

After presenting an activity, the character can ask:

"Would you actually feel like doing this?"

Possible feedback:

- Exactly what I needed.
- Sounds interesting.
- Not today.
- Too much effort.
- Too expensive.
- I don't enjoy this type of activity.

The application stores this feedback in SQLite.

For the initial prototype, feedback should be used to adjust simple preference scores or recommendation penalties.

It does not need to automatically retrain the embedding model.

For example:

If the user repeatedly rejects activities involving social interaction, the system can gradually lower the ranking of activities with high social requirements.

This creates a path toward more personalized recommendations without making the first prototype unnecessarily complicated.

---

# 9. Docker and Deployment Architecture

The application will use Docker to manage its services.

Proposed service structure:

### Frontend container
- Chat interface.
- Character animations.
- Recommendation display.
- User feedback controls.

### Backend container
- FastAPI application.
- Conversation handling.
- Requirement extraction.
- Embedding orchestration.
- Vector retrieval.
- Ranking logic.
- SQLite database access.

### Ollama container
- Local LLM.
- Local embedding model.
- Model inference endpoints.

### Persistent storage
- SQLite database file.
- Ollama model storage.

The backend communicates with Ollama through the Docker network.

The frontend should communicate with the backend rather than directly accessing Ollama.

## Important hosting constraint

The existing DigitalOcean Droplet has:

- 1 vCPU.
- 1 GB RAM.
- 25 GB disk.

This is not a realistic configuration for comfortably running a local LLM and embedding model alongside the application.

The decision to use a Docker-hosted local LLM is retained, but the machine running inference must have sufficient memory and CPU resources.

The existing Droplet should not be assumed capable of running the complete stack. A suitable machine upgrade or a separate machine for model inference may be necessary.

The prototype should be tested with the actual chosen model before final deployment.

---

# 10. Prototype Scope and Priorities

The prototype should demonstrate the complete recommendation workflow rather than attempting to build every future feature.

## Phase 1: Core Infrastructure

- [ ] Create the FastAPI backend.
- [ ] Configure SQLite.
- [ ] Install and configure sqlite-vec.
- [ ] Configure Ollama in Docker.
- [ ] Select a local generation model.
- [ ] Select a local embedding model.
- [ ] Verify backend-to-Ollama communication.

## Phase 2: Activity Dataset

- [ ] Create the activity database schema.
- [ ] Add 20–40 curated activities.
- [ ] Define consistent activity attributes.
- [ ] Create combined embedding text for every activity.
- [ ] Generate activity embeddings.
- [ ] Store vectors with their activity IDs.

## Phase 3: Vector Retrieval

- [ ] Accept a user message.
- [ ] Extract user requirements using the local LLM.
- [ ] Generate the user requirement embedding.
- [ ] Retrieve similar activity vectors.
- [ ] Return the top five to ten candidates.
- [ ] Test similarity results with different user scenarios.

## Phase 4: Recommendation Ranking

- [ ] Apply hard budget constraints.
- [ ] Apply duration constraints when provided.
- [ ] Compare energy compatibility.
- [ ] Compare desired benefits.
- [ ] Rank retrieved candidates.
- [ ] Select the top two suitable activities.

## Phase 5: Character Integration

- [ ] Review the user-provided robot pictures and create the character assets and animations.
- [ ] Connect the frontend chat interface to the backend.
- [ ] Display character responses.
- [ ] Present two recommendations.
- [ ] Display the reasoning behind each recommendation.
- [ ] Add feedback controls.

## Phase 6: Testing and Evaluation

- [ ] Test different moods.
- [ ] Test different budgets.
- [ ] Test low-energy and high-energy scenarios.
- [ ] Test users with different social preferences.
- [ ] Test missing information.
- [ ] Test cases where no activity satisfies the constraints.
- [ ] Verify that explanations match the actual activity records.
- [ ] Verify that vector retrieval returns relevant candidates.

---

# 11. Testing and Success Criteria

The prototype should be evaluated on whether its retrieval and recommendation process works correctly.

Suggested evaluation criteria:

| Metric | What it evaluates |
|---|---|
| Retrieval relevance | Whether retrieved activities match the user's needs |
| Constraint accuracy | Whether recommendations respect hard constraints |
| Recommendation relevance | Whether the top two activities are appropriate |
| Explanation accuracy | Whether the LLM's reasoning matches the activity records |
| Response time | How long retrieval and generation take |
| Feedback usefulness | Whether user feedback can improve future rankings |

Create a small test dataset of predefined user scenarios.

For example:

**Scenario A:** Low energy, $10 budget, wants creativity.

**Scenario B:** High energy, wants social interaction, has two hours.

**Scenario C:** Overwhelmed, no budget, wants something relaxing.

**Scenario D:** Restless, wants a challenge, prefers staying indoors.

For each scenario, manually identify reasonable activities and compare them with the application's recommendations.

This allows the recommendation mechanism to be evaluated independently of how conversational the LLM sounds.

---

# 12. Final Architecture Summary

The revised application is a mood-aware activity recommendation system powered by embedding-based vector similarity.

Its core workflow is:

1. User describes their current situation through a conversational interface.
2. Local LLM extracts the user's mood, needs, and constraints.
3. Embedding model converts the user's requirements into a vector.
4. sqlite-vec retrieves activities with similar vector representations.
5. SQLite filters and ranks activities using structured attributes.
6. The application selects the two strongest suitable matches.
7. Local LLM explains why each activity was recommended.
8. Character presents the recommendations.
9. User feedback is stored for future personalization.

**The key technical component is the comparison between the user's current needs and the benefits offered by each activity.**

The application uses the LLM to understand and communicate, but the recommendation engine is responsible for retrieval, comparison, and selection.

This keeps the system specialized, explainable, and distinct from a general-purpose conversational chatbot.
