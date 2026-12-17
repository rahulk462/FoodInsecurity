import MethodsTable from "@/components/MethodsTable";
export const metadata = { title: "Methods and limitations · Resilient Roots" };
export default function Methods() {
  return (
    <div className="page"><div className="prose">
      <h1>Methods and limitations</h1>
      <p>Short version below. Every decision, with numbers, is logged in <code>docs/methods.md</code> in the project repository.</p>
      <h2>Data</h2>
      <ul>
        <li><b>Field trials:</b> Genomes to Fields maize hybrid trials, 2014–2024: 261 site-years, about 100,000 hybrid × site-year yields, 5,891 hybrids with DNA marker data (2,243 markers after quality control).</li>
        <li><b>Weather at the trials:</b> NASA POWER daily weather shipped with the trial data.</li>
        <li><b>Future climate:</b> LOCA2 downscaled projections from six global climate models, moderate (SSP2-4.5) and high (SSP5-8.5) emissions, averaged to counties.</li>
        <li><b>Corn:</b> USDA NASS county acreage and yield (survey 2000–2025; Census of Agriculture where the survey has no county number, as in New Jersey after 2016) and state planting dates from NASS Crop Progress.</li>
        <li><b>Past weather in every county:</b> NOAA nClimGrid daily maximum and minimum temperature and rain, 2000–2025, averaged to counties by NOAA.</li>
        <li><b>Food insecurity:</b> Feeding America's Map the Meal Gap (2022 data) as republished by County Health Rankings 2025.</li>
        <li><b>Food access:</b> USDA Food Access Research Atlas (2019): residents with low incomes who live more than 1 mile (urban) or 10 miles (rural) from a supermarket or large grocery store, summed from census tracts to counties.</li>
        <li><b>New Jersey pantries:</b> 20 pantries and meal programs from the Community FoodBank of New Jersey locator, around Essex and Union counties only. Addresses checked with the Census geocoder.</li>
      </ul>
      <h2>Steps</h2>
      <ol>
        <li><b>Clean</b> the trials: drop damaged and outlier plots, site-years whose replicate plots disagree completely, and disease trials.</li>
        <li><b>Stress index</b> per site-year: hot days above 35 °C around flowering, peak temperature at flowering, and the water shortfall (evaporation demand minus rain), each scaled and averaged. The same formula, from monthly averages, scores counties in the future.</li>
        <li><b>Genomic prediction:</b> ridge regression on DNA markers (GBLUP), with and without a genotype × environment term. Accuracy is checked on hybrids and years the model has not seen (table below).</li>
        <li><b>Resilience:</b> for each hybrid, how much its yield changes per unit of stress relative to the average hybrid (Finlay–Wilkinson), shrunk toward zero when the hybrid was tested in few places, combined equally with its average yield.</li>
        <li><b>Better farming (technology trend):</b> for each county, a straight line of best fit through 26 years of NASS yields after each year's weather is taken out. Nationally the line climbs about 1.9 bushels per acre a year. Counties with few years borrow strength from their state's line.</li>
        <li><b>Weather effects, by first differencing:</b> we compare each county's change in yield from one year to the next with its change in weather. The steady technology gain becomes a constant in that comparison, and soil and other fixed traits of a county drop out, so the weather effects aren't mixed up with the trend. Factors: heat measured from daily maximum temperature (degree-days above 29 °C), growing warmth, rain, the state's planting date, and winter warmth as a rough stand-in for pests.</li>
        <li><b>County projections:</b> the climate models' monthly changes are added to each county's real daily weather of 2000–2025, the factors recomputed, and the weather effects give the yield lost to climate. Projected yield = technology trend line at mid-century or late century × (1 − that loss). Counties whose summers get hotter than any US corn county saw in 2000–2025 are left blank. The field-trial stress index still ranks the hybrids.</li>
        <li><b>Factor switches:</b> on the map's "Yield change" layer and in each county panel you can switch each factor on or off: better farming, extreme heat, the longer warm season, rain, earlier planting and pests. You can also swap in the old field-trial model. Each factor's effect is the middle value across the six climate models, adjusted slightly so that with everything on you get exactly the headline number.</li>
        <li><b>Overlap:</b> the geometric mean of the crop-risk and food-insecurity percentiles, so a county ranks high only if both are high.</li>
      </ol>
      <h2>How well the models predict</h2>
      <MethodsTable />
      <h2>What this can't tell you</h2>
      <ul>
        <li>It is not a forecast for any year. It describes typical conditions in 2036–2065 and 2070–2099.</li>
        <li>The climate losses come from how farm yields fell in hot years from 2000 to 2025. They are about twice the earlier field-trial estimate (about 13% vs 6% for US corn by mid-century). Farmers may adapt to lasting heat in ways a single hot year doesn't show, so the real loss could be smaller.</li>
        <li>The technology trend is a straight line through 2000–2025. We assume it continues. It might speed up or level off, and the late-century numbers (60 years out) depend on it heavily.</li>
        <li>Pests are only represented by winter warmth, and that effect isn't statistically clear. Planting dates move earlier as springs warm, but that changes yields very little in the data.</li>
        <li>Soils: county soils don't change from year to year, so the method removes them. In the field trials, fields with more organic matter seemed to lose a little less to stress, but the effect was not statistically clear.</li>
        <li>One heat effect is used for all counties. Irrigated farms (much of Nebraska and Kansas) probably lose less, and the effect of higher CO₂ isn't modelled.</li>
        <li>The hybrids are experimental test crosses from public trials, not commercial seed.</li>
        <li>The genome scan found no single marker that passes the significance threshold. Candidate genes are leads only.</li>
        <li>Crop risk measures exposure of corn production. It does not mean local residents eat that corn; most field corn becomes feed, ethanol or exports.</li>
        <li>Food insecurity figures are from 2022 and are county averages that hide differences within a county.</li>
        <li>Food access is from 2019 and measures distance in a straight line, not travel time. It is shown next to the overlap score, not added into it.</li>
        <li>The New Jersey pantry list is partial, so we do not report how far residents live from a pantry.</li>
      </ul>
    </div></div>
  );
}
