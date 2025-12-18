import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

model_name = "google/flan-t5-large"

print("🔄 Loading Flan-T5-Large model...")
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSeq2SeqLM.from_pretrained(
    model_name,
    torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
    device_map="auto"
)
print("✅ Flan-T5-Large loaded successfully.")

def generate_explanation_llm(verdict, reasons, subscores, savings, job_title, location, emi, income):
    """
    Generate a detailed loan decision explanation using Flan-T5, with opening message.
    """
    if verdict.lower() == "approved":
        opening_line = "🎉 Congratulations! Your loan application has been approved."
    else:
        opening_line = "❌ We regret to inform you that your loan application has been rejected."

    prompt = f"""
{opening_line}

You are an expert bank loan officer. Write a detailed and clear decision summary explaining why this applicant's loan is {verdict.lower()}.

Include:
- The main reasons supporting the decision, explained clearly.
- Financial factors impacting the decision, with examples.
- How the applicant's job stability and location influence the decision.
- The role of monthly savings, income, and EMI in the evaluation.
- If rejected, explain the main risk factors and suggestions to improve.
- If approved, mention the strengths and any precautions to maintain good standing.

Applicant Data:
- Decision: {verdict}
- Key Reasons: {', '.join(reasons)}
- Financial Score: {subscores.get('financial', 0):.2f}
- Job Score: {subscores.get('job', 0):.2f} ({job_title})
- Geo Score: {subscores.get('geo', 0):.2f} ({location})
- Monthly Savings: ₹{savings:,.0f}
- Monthly Income: ₹{income:,.0f}
- EMI: ₹{emi:,.0f}

Write the output as numbered points, each point covering one aspect.
"""

    inputs = tokenizer(prompt, return_tensors="pt", max_length=1024, truncation=True).to(model.device)
    outputs = model.generate(
        **inputs,
        max_new_tokens=350,
        temperature=0.7,
        do_sample=True,
        repetition_penalty=2.0,
        no_repeat_ngram_size=3
    )
    output = tokenizer.decode(outputs[0], skip_special_tokens=True).strip()
    output = "\n".join(line.strip() for line in output.splitlines() if line.strip())
    return output

def generate_explanation_fallback(verdict, reasons, subscores, savings, job_title, location, emi, income):
    if verdict.lower() == "approved":
        opening_line = "🎉 Congratulations! Your loan application has been approved."
    else:
        opening_line = "❌ We regret to inform you that your loan application has been rejected."

    return (
        f"{opening_line}\n"
        f"Reason(s): {', '.join(reasons)}\n"
        f"Strength(s): Good financial habits\n"
        f"Weakness(es): Low stability in job or location\n"
        f"Suggestion: Improve savings and maintain stable income"
    )

def generate_explanation(*args, use_llm=True, **kwargs):
    try:
        if use_llm:
            return generate_explanation_llm(*args, **kwargs)
        else:
            return generate_explanation_fallback(*args, **kwargs)
    except Exception as e:
        print(f"⚠ LLM failed, using fallback: {e}")
        return generate_explanation_fallback(*args, **kwargs)
