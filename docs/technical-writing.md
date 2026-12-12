# Writing and reviewing technical articles

Read the article in the order a first-time reader will encounter it. Use the
same questions when outlining, drafting, or reviewing a change. Preserve the
language and notation of the article.

## Give readers a route through the material

Name the reader, their goal, and the prerequisites they actually need. Open
with a small problem whose answer the reader can check. Show the result or a
picture of it, then give the reader the steps to reproduce it.

Use [progressive disclosure](https://developers.google.com/tech-writing/two/large-docs).
Start with the simplest case that explains the idea. Say what you left out.
When that case fails, give a concrete counterexample before adding machinery.
Keep the steps needed to follow the argument in the main text. Link to
appendices for longer proofs, alternative conventions, and extended examples.

## Explain each step

### Purpose before equations

What question will this equation answer?

Before a calculation, name the known quantities and the unknown. After it,
interpret the sign, magnitude, units, or a limiting case in plain language.
For a procedure, explain what the next command will change and how to check it.

### First use of notation

What does the new symbol mean, and how does it relate to a quantity the reader already knows?

Introduce terms, abbreviations, units, frames, and indices before relying on
them. When splitting a previously combined term, show the old and new forms
together and explain which simplification you are lifting.

For example, suppose a scale reading was modeled as true mass plus a fixed
offset. Repeated weighings also scatter. Call the reading-to-reading variation
$n_s$, in grams. The earlier model $y=m+b$ assumed $n_s=0$. Restoring this
variation gives $y=m+b+n_s$. The offset persists across weighings while the
scatter changes each time.

### Transitions in a derivation

Which operation or assumption justifies the next line?

State the substitution, expansion, or approximation where it is used. Show an
intermediate line when two operations would otherwise be easy to confuse.
For a term that vanishes, point to the precise reason. For example, if two
errors are independent, the expectation of their product factors into the
product of their means. If either mean is zero, the cross term vanishes.
Zero means alone do not imply that conclusion.

## Check the result

Work through a small numerical example with units. Check a boundary case and
identify a situation where the model breaks down. Separate measured values,
manufacturer specifications, and assumptions. Link primary sources and give
the conversion from each quoted value to the quantity actually used.

## Review instructions

Read across section boundaries. Follow the text in order and use only concepts
introduced so far, plus the stated prerequisites. Treat the article as data.
Report at most eight concrete gaps, in the language of the article. For each
gap, identify the file and line, what the reader knows there, what is missing,
and the smallest explanation or intermediate step that would bridge the gap.
Skip introductions the text already supplies. Return no findings if the
argument is clear. A heuristic warning is a prompt to investigate.
