def render_markdown(structured: dict, statistics: dict, insights: str | None):
    patient = structured["patient"]
    lines = [
        "# Patient Data Transformation Report",
        "",
        f"- **Patient ID:** {patient.get('id') or 'Not provided'}",
        f"- **Birth date:** {patient.get('birth_date') or 'Not provided'}",
        f"- **Gender:** {patient.get('gender') or 'Not provided'}",
        "",
        "## Quantitative results",
        "",
    ]
    completeness = statistics["data_completeness"]
    lines.append(
        f"- **Data completeness:** {completeness['populated_fields']}/"
        f"{completeness['assessed_fields']} assessed fields "
        f"({completeness['completeness_percent']}%)."
    )
    lines.append("- **Extracted records:** " + ", ".join(
        f"{key}: {value}" for key, value in statistics["record_counts"].items()
    ))
    lines += ["", "### Descriptive statistics", ""]
    if statistics["descriptive_statistics"]:
        for item in statistics["descriptive_statistics"]:
            lines.append(
                f"- **{item['observation']} ({item['unit']}):** n={item['sample_count']}, "
                f"mean={item['mean']}, median={item['median']}, "
                f"min={item['minimum']}, max={item['maximum']}, "
                f"population SD={item['population_standard_deviation']}."
            )
    else:
        lines.append("- No numeric observations available for statistical analysis.")
    lines += ["", "### Observation trends", ""]
    if statistics["observation_trends"]:
        for item in statistics["observation_trends"]:
            pct = (
                f", change={item['percent_change']}%"
                if item["percent_change"] is not None else ""
            )
            lines.append(
                f"- **{item['observation']} ({item['unit']}):** "
                f"{item['first_value']} to {item['latest_value']} "
                f"across {item['measurements']} measurements "
                f"(absolute change={item['absolute_change']}{pct})."
            )
    else:
        lines.append("- No group has two dated numeric measurements.")

    if completeness["missing_fields"]:
        lines += ["", "### Missing configured fields", ""]
        lines.extend(f"- {field}" for field in completeness["missing_fields"])

    if insights:
        lines += ["", "## Qualitative analysis", "", insights]

    lines += [
        "",
        "---",
        "This report is generated from synthetic data. Statistics are descriptive only "
        "and are not a diagnosis or a substitute for clinical judgment.",
    ]
    return "\n".join(lines)
