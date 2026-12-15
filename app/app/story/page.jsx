export const metadata = { title: "Story · Resilient Roots" };

// Rahul's story, in his words (edited for the site).
export default function Story() {
  return (
    <div className="page"><div className="prose">
      <h1>Thatha&rsquo;s question, again</h1>

      <h2>Thatha</h2>
      <p>Thatha, my grandfather, was a plant genetics researcher during India&rsquo;s Green Revolution in the 1970s. He told me
        stories about the crop strains he worked on: plants bred to get through harsh conditions so that more people could
        eat. Those stories were the start of my interest in the life sciences.</p>
      <p>After he passed away, I drifted away from that childhood interest.</p>

      <h2>The pantry line</h2>
      <p>Years later, I started volunteering at a food pantry in New Jersey. Week after week, the lines were long, and the food
        ran out before everyone was served. I had never seen food insecurity up close like that, as something immediate and
        everywhere.</p>
      <p>I wanted to understand it. I started reading about how science could help: how modern genomics and gene editing
        can help breed crops that hold up against pests, drought and a changing climate.</p>
      <p>When I talked about it with my parents, my dad said, &ldquo;You sound just like your grandfather!&rdquo; It felt like
        I had found my way back to the same question that drew Thatha to science.</p>

      <h2>This project</h2>
      <p>Resilient Roots is my attempt to ask that question with today&rsquo;s tools. It uses ten years of public field trials,
        in which breeding programs across the US plant the same corn hybrids in dozens of locations and share everything:
        yields, weather, soil and DNA. From those, it asks which corn genetics hold up when heat and drought hit at
        flowering.</p>
      <p>Then it asks where that matters most. Using climate projections and county food-insecurity estimates, it looks for
        places where corn is most exposed to hotter, drier summers and where many families already can&rsquo;t count on
        enough food. Across the country those mostly aren&rsquo;t the same places, with one big exception: the lower
        Mississippi Delta. In New Jersey, it&rsquo;s Salem and Cumberland counties.</p>
      <p>The Green Revolution showed that genetics can change how much food a place grows. It also showed that the gains
        depend on conditions the seed was bred for. Those conditions are changing, and this project tries to show where,
        and which genetics hold up.</p>
      <p className="small muted">How the numbers were made, and what they can&rsquo;t tell you, is on the <a href="/methods/">methods page</a>.</p>
    </div></div>
  );
}
