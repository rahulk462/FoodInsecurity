---
title: "Resilient Roots: Linking Genomic Prediction of Corn Stress Tolerance to County Climate Risk and Food Insecurity in the United States"
author: "Rahul Kanda"
date: "December 2026"
---

<div class="affil">Independent college research project · Code and data pipeline: github.com/rahulk462/FoodInsecurity</div>

<div class="abstract">

**Abstract.** Climate change threatens corn yields, and the places where corn is most exposed are not always the places that can least afford a bad harvest. This project builds one open pipeline that connects three scales: the genetics of corn hybrids, the projected climate of every U.S. county, and county food insecurity. Using 101,570 hybrid-by-environment yield records from the Genomes to Fields (G2F) trials (2014–2024; 5,891 genotyped hybrids; 261 environments), I built a portable heat-and-drought stress index, fit genomic prediction models with and without genotype-by-environment (G×E) terms, scored each hybrid's resilience, projected corn yield change for 3,109 counties with six downscaled CMIP6 climate models and a model of 26 years of observed county yields, and overlaid the results on county food-insecurity rates. Genomic prediction reached a within-environment correlation of 0.31 for untested hybrids, rising to 0.33 with a G×E reaction-norm term. Stress stability was about 24% heritable from markers, but no single marker was significant. County projections come from a first-difference model of U.S. county yields, 2000–2025, in which each degree-day above 29 °C costs about 0.55% of yield. Climate change alone lowers production-weighted corn yields by about 13% by mid-century under moderate emissions and 56% by late century under high emissions, roughly twice what the trial-based stress index implies. Factor by factor, by mid-century under moderate emissions, extreme heat costs about 16%, a longer warm season gives back about 4%, and rain, planting dates and pests each change yields by less than 1%. A weather-adjusted technology trend of +1.9 bushels per acre per year more than offsets the mid-century loss under moderate emissions (net +12% versus 2025) but not the late-century loss under high emissions (net −24%). Counties where crop risk and food insecurity are both high cluster in the lower Mississippi Delta; in New Jersey, Salem and Cumberland counties stand out. The new result of this project is that **heat and drought stress barely reshuffle which hybrids yield best**: the genetic correlation between a hybrid's yield in low-stress and high-stress trials is 0.94 (95% CI 0.91–0.98), there is almost no trade-off between yield level and stress stability (cross-fitted r = −0.07), and hybrids in the top 10% under low stress keep about 89% of their advantage under high stress. Because a better stress response pays off in proportion to how much stress rises, its value grows with warming: from 14–24% of the value of higher yield potential by mid-century under moderate emissions to 48–83% by late century under high emissions. Two other hypotheses did not hold up and are reported as such.

</div>

# 1. Introduction

Corn (maize) is the most-produced grain in the United States. It feeds livestock, supplies ethanol and sweeteners, and supports the economies of thousands of rural counties. It is also sensitive to heat: yields drop sharply when daytime temperatures pass about 30 °C, and especially when heat or drought hits around flowering (Schlenker and Roberts 2009; Lobell et al. 2014). Global studies agree that each degree of warming lowers corn yields by several percent unless farmers adapt (Zhao et al. 2017).

Plant breeding is one of the main ways agriculture adapts. My grandfather was a plant genetics researcher during India's Green Revolution in the 1970s, working on crop strains bred to get through harsh conditions so that more people could eat. Volunteering at a food pantry in New Jersey, where the food often ran out before the line did, brought his question back to me in a new form: can modern genomic tools help pick corn hybrids that hold up under the climate that is coming, and can we point to the places where a failure would hurt people the most? Food insecurity, meaning a lack of reliable access to enough affordable, nutritious food, affected about 44 million people in the United States in 2022, roughly one in eight (Rabbitt et al. 2023). Many of the most food-insecure counties are rural and agricultural.

Each piece of this problem has been studied, but usually on its own. Genomic prediction of hybrid yield across environments is well established (Jarquín et al. 2014), and the public G2F project has released ten years of multi-environment hybrid trials (McFarland et al. 2020). Climate impact studies project county yield changes, and food-security research maps hunger. This project joins these scales in one reproducible pipeline: from single-nucleotide polymorphisms (SNPs) in hybrids, to a stress index that can be computed for both trial sites and future county climates, to a county "overlap" score that is high only where crop risk and food insecurity are both high.

The project had two goals. The first was to build the full pipeline, from raw data to a public web map and plain-English county reports. The second, reported in Section 4.6, was to use the data to test a question breeders care about: **do hybrids that hold up under stress have to give up yield, and will today's best hybrids still be the best in a hotter climate?** If stress strongly re-ranked hybrids, the right hybrid for a county would change as its climate changes, and the projections would need hybrid-specific stress responses. If it does not, choosing for high yield already captures most of the benefit.

# 2. Data

All sources are public. Every download, file and processing decision is logged with an identifier (D-xxx) in `docs/methods.md` in the repository.

**Field trials.** The Genomes to Fields Genotype-by-Environment Prediction Competition release (2025 edition; DOI 10.25739/78mn-4394) provides plot-level yield, flowering dates, field metadata, daily weather (NASA POWER) and hybrid genotypes for G2F trials from 2014 to 2024. After cleaning (Section 3.1) the data contain 137,839 plots, summarized as 101,570 hybrid × environment means for 5,891 genotyped hybrids in 261 environments at 43 sites in 20 U.S. states and Ontario (Figure 1). Most G2F hybrids are experimental crosses of diverse inbreds onto a small number of commercial-type "tester" lines, not seed sold to farmers.

**Genotypes.** The release provides 2,425 SNPs per hybrid, imputed with the Maize Practical Haplotype Graph on the B73 RefGen_v5 reference genome (Hufford et al. 2021). Gene models for candidate-gene lookup come from MaizeGDB (Zm-B73-REFERENCE-NAM-5.0, annotation Zm00001eb.1), on the same reference, so no coordinate conversion was needed.

**Climate projections.** Monthly mean daily maximum and minimum temperature and precipitation from LOCA2-downscaled CMIP6 models (Pierce et al. 2023) at 1/16° resolution were averaged to 2023 Census county boundaries. Six models were used (ACCESS-CM2, EC-Earth3, GFDL-ESM4, IPSL-CM6A-LR, MIROC6, MPI-ESM1-2-HR) under SSP2-4.5 ("moderate emissions") and SSP5-8.5 ("high emissions"). A seventh, CanESM5, was skipped because its monthly precipitation is not on the LOCA2 server. Periods: baseline 1991–2020, mid-century 2036–2065, late century 2070–2099.

**Observed county weather.** Daily maximum and minimum temperature and precipitation for every county, 2000–2025, come from NOAA's nClimGrid-Daily county averages (Durre et al. 2022). State planting progress ("% planted" by week, 2000–2025) comes from the USDA NASS Crop Progress reports.

**Corn production.** USDA NASS county corn-for-grain harvested area and yield. Survey yields for 2000–2025 feed the farm-yield model (Section 3.6); 2018–2025 survey means of acreage, filled with the 2022 (else 2017) Census of Agriculture where survey estimates do not exist (for example, all of New Jersey after 2016).

**Food insecurity and food access.** County food-insecurity rates are Feeding America's Map the Meal Gap estimates for 2022, as distributed in the 2025 County Health Rankings analytic file. Food access is the USDA Economic Research Service Food Access Research Atlas (2019): the share of residents who are low-income and live more than 1 mile (urban) or 10 miles (rural) from a supermarket (Rhone et al. 2017).

**Geography and local food network.** Census TIGER/Line 2023 cartographic boundary files supply county boundaries and FIPS codes. For New Jersey, 20 food pantry and meal sites in Essex and Union counties came from the Community FoodBank of New Jersey locator and were geocoded with the Census geocoder.

![**Figure 1.** G2F trial sites used in this study, colored by their mean stress index (Section 3.3). Larger circles mark sites with more trial years.](../figures/phase4_stress_sites.png){width=58%}

# 3. Methods

The pipeline is a Python package (`resilient_roots`) run step by step with one command (`rr-run --crop corn --step <name>`). The crop is a parameter, so soybean or wheat trials could be added later. Code, tests and the decision log are in the repository.

## 3.1 Cleaning the field data

Environment identifiers were standardized as SITE_YEAR. Plots were removed in this order: missing or non-positive yield (9,039 plots); stand count below half the environment median (1,114); more than half the plants lodged (8,396); yield more than 3.5 robust z-scores from the environment median (968); and hybrid without genotype data (1,793). Whole environments were dropped if they had fewer than 50 hybrids, an entry-mean repeatability below 0.1 (replicate plots of the same hybrid were uncorrelated, so yields carried no genetic signal), were disease-inoculation trials, or lay outside North America (33 of 294 environments). Irrigated trials were kept and flagged because they contribute the hottest sites. Each hybrid × environment value is the mean of its clean plots.

## 3.2 Genotype matrix

SNPs with more than 20% missing calls or minor allele frequency below 0.05 were dropped (2,425 → 2,243). Remaining missing calls (about 3%) were mean-imputed, and genotypes were coded 0/1/2. A principal component analysis showed population structure that follows the tester parent. The genomic relationship matrix used VanRaden's (2008) first method: $G = ZZ'/2\sum_k p_k(1-p_k)$, where $Z$ is the centered genotype matrix and $p_k$ is the allele frequency at SNP $k$.

## 3.3 A portable stress index

To compare trial sites with future county climates, stress has to be measured the same way in both. County projections are available only as monthly means, so the index uses three features that can be computed from 12 monthly values of daily maximum temperature, minimum temperature and rainfall: (1) expected days above 35 °C within ±14 days of flowering, (2) mean daily maximum temperature in that window, and (3) water deficit, the sum of Hargreaves potential evapotranspiration minus rainfall within ±30 days of flowering. Flowering date at trials comes from planting date plus days to silking; for counties it comes from a fit on latitude (day of year ≈ 18.0 + 4.45 × latitude). Hot days are computed from monthly means with a normal approximation using the observed spread of daily maxima (σ = 2.84 °C). The **stress index** is the mean of the three features' z-scores, with means and standard deviations fixed from the 258 trial environments that have weather data. These monthly-based features agree closely with the same features computed from daily weather (r = 0.91–0.97). The index explains the same information as the first principal component of the three features (r = 0.995) and correlates −0.35 with environment mean yield.

## 3.4 Genomic prediction models

All models predict a hybrid's yield deviation from the environment mean, plus an environment mean. **Baselines:** the environment mean alone, and the environment mean plus the hybrid's mean in other environments. **Model A (GBLUP):** ridge regression on all 2,243 centered SNPs, equivalent to genomic best linear unbiased prediction with the VanRaden matrix. **Model B:** Model A plus a ridge regression of environment means on five environmental covariates (the three index features, growing degree days and flowering-window rain), used when the environment is new. **Model C:** Model B plus a reaction-norm G×E term, the products of the top 50 SNP principal components and the five covariates, which is the G∘Ω kernel of Jarquín et al. (2014) written as features. Three cross-validation schemes were used: **CV1**, new hybrids in known environments (five folds by hybrid); **CV0**, known hybrids in new environments (five folds by year); and **CV00**, new hybrids in new environments. The metric is the Pearson correlation between predicted and observed yield within each test environment, averaged over environments, plus root-mean-square error (RMSE).

## 3.5 Resilience scores and stability scan

For each hybrid tested in at least 8 environments spanning at least 1 unit of stress (4,512 hybrids), a Finlay–Wilkinson-type regression (Finlay and Wilkinson 1963) was fit:

$$y_{ij} - \mu_j = a_i + b_i (S_j - \bar S) + e_{ij},$$

where $y_{ij}$ is the yield of hybrid $i$ in environment $j$, $\mu_j$ is the environment mean, and $S_j$ is the stress index. Here $b_i$ is the hybrid's sensitivity relative to the average hybrid: 0 means average, positive means it holds up better under stress. Raw slopes are noisy, so they were shrunk toward zero by empirical Bayes, multiplying each by $\tau^2/(\tau^2 + se_i^2)$, where $\tau^2$ is the estimated true variance of slopes. The **resilience score** is the average of the z-scores of adjusted mean yield and shrunk slope. A genome-wide scan tested each SNP against the raw slope with a mixed model (kinship random effect plus 3 principal components, in the style of EMMAX; Kang et al. 2010). Genes within ±250 kb of the top peaks were pulled from MaizeGDB.

## 3.6 County crop-risk projections

Two yield models are used. The **trial model** carries the hybrids into the future; the **farm-yield model** gives the headline county losses.

**Trial model.** For every county, model, scenario and year, the same three features and stress index were computed from LOCA2 monthly data with identical code and scaling. A county period is projected only if its features and index lie inside the range seen in the trials, to avoid extrapolation. The yield change for the average hybrid is $100 \times \beta \times \Delta S / \bar y$, where $\beta = -1.00$ Mg/ha per stress unit is the slope of environment mean yield on stress, $\Delta S$ is the change from the county's own LOCA2 baseline, and $\bar y = 9.7$ Mg/ha is the trial grand mean. Using each county's change from its own baseline cancels most of the difference between LOCA2 and the trial weather data. Each hybrid's projected yield adds its own level and Finlay–Wilkinson slope (Section 3.5).

**Farm-yield model.** Trials are few and well managed, so the county losses are estimated from real farm yields instead. For each county and pair of consecutive NASS survey years (29,268 year-to-year changes in 1,894 counties), I regressed the change in log yield on the change in growing-season weather (1 April–30 September): degree-days at 10–29 °C, degree-days above 29 °C ("extreme heat", computed from daily maximum and minimum temperature; Schlenker and Roberts 2009), rainfall and its square, the December–February mean minimum temperature as a pest proxy, and the state's median planting date. Observations were weighted by harvested acres, with standard errors clustered by year. Taking year-to-year differences removes everything fixed about a county, such as soil, irrigation and typical management, and turns a steady technology gain into the constant, so weather effects and the technology trend cannot be mixed up. A model in levels with county effects and state trends was fitted as a check. The **technology trend** is a straight line of weather-adjusted yield on year for each county with at least 10 survey years, shrunk toward the state slope according to its standard error. Where the fitted line falls (90 counties, mostly in Montana and Colorado, where irrigated acreage has shrunk), the trend is set to zero for projection, since technology does not go backwards. To project, the change in each LOCA2 model's monthly temperature and rainfall between 2000–2025 and the future period was added to each county's observed daily weather (the "delta method"), so future heat waves keep the shape of real ones. The climate effect is $\exp(\sum_k \beta_k \Delta x_k) - 1$, and projected yield is the county's technology-trend yield in that period times (1 + climate effect). Planting dates were shifted earlier by 2.65 days per °C of spring warming, as estimated from the Crop Progress data. Counties whose future extreme heat exceeds the 99th percentile of observed county-years (275 degree-days above 29 °C) are not projected. Bushels at risk equal harvested acres × technology-trend yield × climate loss, and the **crop-risk score** is its percentile rank (0–100) among projected counties.

## 3.7 Food-insecurity overlay

Food-insecurity rates were joined by five-digit FIPS code. The **overlap score** is the geometric mean of the crop-risk percentile and the food-insecurity percentile, $\sqrt{p_{risk} \times p_{FI}}$, so a county scores high only when both are high. Each top county was checked for data artifacts (small population, census-only acreage, small projected loss, wide climate-model disagreement, little corn). The overlap score does not claim that local corn feeds local residents. It marks places where the farm economy is exposed to climate stress and many households already struggle to afford food.

## 3.8 New analysis: does stress resilience cost yield?

The tests in this section were written into the code before the main result was examined (methods log D-1301), with one exception: the within-year placebo described below was added after the first results were seen, because the odd-versus-even-year placebo showed that comparing different years alone lowers the genetic correlation.

**Genetic correlation across stress.** Environments were split at the median stress index into low- and high-stress halves (129 each). For each hybrid with at least four environments in each half (3,144 hybrids), I computed its mean yield deviation in each half. The correlation between the two means, $r$, is weakened by measurement noise, so it was corrected using each half's reliability, the Spearman–Brown-adjusted correlation between two random subsets of each hybrid's environments in that half:

$$r_g = \frac{r(\bar d_{low}, \bar d_{high})}{\sqrt{rel_{low} \cdot rel_{high}}}.$$

This is the "genetic correlation across environments" used in quantitative genetics (Falconer 1952; Burdon 1977). $r_g = 1$ means stress does not change the ranking of hybrids at all; $r_g$ near zero or negative would mean a strong trade-off. A simulation test in the repository confirms that this estimator recovers known values. Confidence intervals come from 500 bootstrap resamples of hybrids.

**Placebos.** To check that a value below 1 is not an artifact of the method, the same estimator was applied to 200 random 50/50 splits of environments, to a structured split with no stress meaning (odd versus even years), and to 100 random splits made within each year.

**Retained advantage.** Hybrids in the top 10% on one random half of their low-stress environments were selected. Their advantage was then measured on the other half (an independent replicate) and in the high-stress environments.

**Cross-fitted trade-off test.** Estimating a hybrid's yield level and its stress slope from the same data can create a false correlation, because the same noise enters both. So yield level was estimated from one random half of each hybrid's environments and the slope from the other half, averaged over 20 random splits and both directions.

**Robustness.** The genetic correlation was recomputed for extreme terciles of stress, rain-fed trials only, the first principal component instead of the index, heat features only, water deficit only, the classic split by environment mean yield, within-year comparisons, a stricter minimum of 8 environments per class, and leaving out each year in turn.

**Value of a better stress response.** A hybrid that is one standard deviation (SD) better in stress slope gains $SD_b \times \Delta S$ Mg/ha when stress rises by $\Delta S$, while a hybrid one SD better in yield level gains $SD_a$ everywhere. The ratio $SD_b \Delta S / SD_a$ says how much a better stress response is worth compared with higher yield potential. $SD_a$ is the reliability-corrected SD of hybrid yield level. $SD_b$ has two estimates: the Finlay–Wilkinson value ($\sqrt{\tau^2}$, likely too high because year-to-year noise for each hybrid is not in the slope standard errors) and the value implied by the within-year $r_g$. If low and high classes differ in mean stress by $2h$, then $r_g = (V_a - h^2 V_b)/(V_a + h^2 V_b)$, which can be solved for $V_b = SD_b^2$.

**Side checks.** Two other hypotheses were tested and reported regardless of outcome: (a) whether yield responds as strongly to stress within a site (year to year) as across sites, using regressions of environment mean yield on stress with site and year fixed effects and site-clustered standard errors; and (b) whether counties with larger projected losses already have worse food access, nationally and within states.

# 4. Results

## 4.1 Genomic prediction

Genomic prediction of untested hybrids in known environments (CV1) reached a within-environment correlation of 0.31, and the G×E reaction-norm term raised it to 0.33, an improvement of about 7% (Table 1). When the environment itself was new (CV0, CV00), the G×E term added nothing measurable. The reason is that the five covariates explain only 23% of the variation in environment means, so most of the error comes from not knowing how good a new environment will be. Covariates did reduce RMSE for new environments (2.89 → 2.74 Mg/ha).

<div class="table-caption">**Table 1.** Cross-validation results. *r* = mean within-environment correlation between predicted and observed yield (± SD over folds).</div>

| Scheme | Model | *r* | RMSE (Mg/ha) |
|---|---|---|---|
| CV1: new hybrids, known environments | A: GBLUP | 0.312 ± 0.015 | 1.64 |
| | B: A + environmental covariates | 0.312 ± 0.015 | 1.64 |
| | C: B + G×E reaction norm | **0.334 ± 0.014** | **1.62** |
| CV0: known hybrids, new years | Hybrid-mean baseline | 0.330 ± 0.084 | 2.91 |
| | A: GBLUP | 0.295 ± 0.079 | 2.89 |
| | C: B + G×E reaction norm | 0.291 ± 0.081 | 2.75 |
| CV00: new hybrids, new years | A: GBLUP | 0.224 ± 0.089 | 2.88 |
| | C: B + G×E reaction norm | 0.229 ± 0.087 | 2.79 |

## 4.2 Resilience and the stability scan

Raw Finlay–Wilkinson slopes had an SD of 0.77 Mg/ha per stress unit, but most of that was sampling noise. The estimated true SD was 0.33. After shrinkage, adjusted mean yield and stability were essentially uncorrelated (r = 0.01), so the resilience score is not just yield in disguise (Figure 2). The marker-based heritability of stability was 0.24. No SNP passed the Bonferroni threshold (p < 2.2 × 10⁻⁵); the smallest p-value was 6.7 × 10⁻⁴, and the genomic inflation factor was 0.89, so the scan was not inflated (Figure 3). Stability appears to be controlled by many genes of small effect, at least at this marker density. The 140 genes near the ten top peaks are leads, not findings.

<div class="figrow">

![**Figure 2.** Adjusted mean yield versus shrunk stress slope for 4,512 hybrids, colored by resilience score.](../figures/phase6_quadrant.png)

![**Figure 3.** Genome scan for stress stability. The dashed line is the Bonferroni threshold; no SNP crosses it.](../figures/phase6_manhattan.png)

</div>

## 4.3 County crop risk

**Weather effects on farm yields.** In the first-difference model, each degree-day above 29 °C lowers yield by **0.55%** (SE 0.10). This is close to Schlenker and Roberts' (2009) estimate, nearly the same in 2001–2012 and 2013–2025 (−0.56 and −0.53), and the same in the levels model (−0.54). Moderate heat (degree-days at 10–29 °C) and rain help slightly. The pest proxy (−0.29% per °C of warmer winter minimum, SE 0.30) and planting date (−0.01% per day later, SE 0.15) are not distinguishable from zero. In the G2F trials, soil organic matter raised yields, but neither organic matter nor sand content significantly changed how much stress cut yield. The model explains 32% of year-to-year yield changes.

**Technology trend.** With each year's weather removed, national yields climb **1.93 bushels per acre per year** (SE 0.14), from about 136 bushels per acre in 2000 to 184 in 2025 (Figure 4). Removing weather halves the uncertainty of the trend.

**Projections.** 94% of counties are inside the observed heat range at mid-century under moderate emissions, and 67% by late century under high emissions. Table 2 and Figure 5 show each factor on its own, on the same scale. By mid-century under moderate emissions, better seed and farming add +29.0%, extreme heat takes away 16.4%, and the longer, warmer season gives back +4.3%. Rain (−0.1%), earlier planting (+0.1%) and the pest proxy (−0.6%) each change yields by less than 1%. All climate factors together cut yields by 13%, and with the technology trend the net is +12% versus 2025. Most corn counties gain on net (Figure 6). The exceptions are the southern Plains, the Delta and dryland Montana. By late century under high emissions, extreme heat (−61%) outweighs both the warmer season (+15%) and the technology trend (+71%), and yields fall 24% below today's. The highest crop-risk scores, which measure bushels lost to climate rather than the net change, are in central Illinois and eastern Nebraska, where the most corn meets the largest rise in extreme heat (Figure 7).

<div class="table-caption">**Table 2.** What each factor does to corn yield: production-weighted averages over counties with corn inside the observed heat range, % versus 2025. Factors multiply, so the net is not their simple sum. Soils showed no clear effect (Section 4.3) and are not in the projection.</div>

| Scenario and period | Better farming | Extreme heat | Warmer season | Rain | Planting | Pests | All climate | Net vs 2025 | Trial model |
|---|---|---|---|---|---|---|---|---|---|
| Moderate emissions, 2036–2065 | +29.0% | −16.4% | +4.3% | −0.1% | +0.1% | −0.6% | −13.4% | **+11.9%** | −6% |
| Moderate emissions, 2070–2099 | +67.6% | −28.7% | +7.3% | −0.1% | +0.1% | −1.0% | −24.4% | **+27.4%** | −10% |
| High emissions, 2036–2065 | +29.0% | −24.3% | +6.1% | −0.1% | +0.1% | −0.7% | −20.2% | **+3.1%** | −9% |
| High emissions, 2070–2099 | +71.0% | −60.6% | +14.7% | −0.1% | +0.1% | −1.6% | −55.5% | **−23.9%** | −23% |

**The two models compared.** The farm-yield climate loss is roughly twice the trial-based one at mid-century, and the two agree only moderately on which counties lose most (r = 0.54 across corn counties). Degree-days above 29 °C rise steeply with warming, while the trial index averages heat with weaker drought terms and is built from monthly means that smooth out heat waves. The trial model is still used for the hybrid comparisons. Under moderate emissions at mid-century, the five most resilient hybrids are projected at a median of 10.9 Mg/ha across counties and the five least resilient at 6.9 Mg/ha.

![**Figure 4.** U.S. corn yield (acre-weighted counties), with each year's weather removed, and the line of best fit (+1.93 bushels per acre per year).](../figures/phase14_national_trend.png)

![**Figure 5.** What each factor does to U.S. corn yield (production-weighted, % versus 2025), one bar per factor on a shared scale, and the net change (dark bar).](../figures/phase14_factor_breakdown.png)

![**Figure 6.** Corn yield around 2050 versus today, moderate emissions, with the technology trend and every climate factor combined. Light grey: little or no corn. Hatched: heat beyond what U.S. corn counties saw in 2000–2025.](../figures/phase14_net_change_map.png){width=80%}

![**Figure 7.** Corn crop-risk score (0–100) by county, moderate emissions, 2036–2065. Grey hatching marks counties whose future heat is beyond what U.S. corn counties saw in 2000–2025.](../figures/phase7_crop_risk_map.png){width=80%}

## 4.4 Overlap with food insecurity

Across all counties, crop risk and food insecurity are negatively correlated (r = −0.17), because the large corn counties of the upper Midwest have low food insecurity. The overlap score therefore picks out the exceptions. The top overlap counties are almost all in the lower Mississippi Valley: 22 of the top 25 are Delta counties in Mississippi, Arkansas and Louisiana (Figure 8, Table 3). There, heavy corn acreage meets some of the largest projected climate losses in the country (about −31% to −35% by mid-century under moderate emissions, with a climate-model range of roughly −8% to −55%) and food-insecurity rates of 19–25%. Even with the technology trend, most of these counties are projected below today's yields by mid-century. Food access agrees with this ranking without being part of it: in the 25 top overlap counties, the median share of low-income residents far from a supermarket is 17%, against 7% for all counties.

![**Figure 8.** Bivariate map of crop risk and food insecurity (moderate emissions, 2036–2065). The darkest counties are high on both.](../figures/phase8_overlap_map.png){width=72%}

<div class="table-caption">**Table 3.** Top ten overlap counties, moderate emissions, 2036–2065. Climate effect: median of six climate models (range in brackets). Net: technology trend and climate combined, versus 2025.</div>

| County | Overlap | Crop risk | Food insecurity | Climate effect | Net vs 2025 | Check flag |
|---|---|---|---|---|---|---|
| Washington, MS | 98 | 97 | 22% | −34% (−54 to −8) | −8% | — |
| Madison, LA | 97 | 97 | 22% | −34% (−54 to −7) | −7% | — |
| Leflore, MS | 97 | 98 | 21% | −33% (−50 to −12) | −4% | — |
| East Carroll, LA | 96 | 93 | 23% | −34% (−55 to −7) | −9% | — |
| Tensas, LA | 96 | 95 | 21% | −33% (−53 to −9) | −7% | small population |
| Yazoo, MS | 95 | 92 | 22% | −32% (−54 to −12) | −1% | — |
| Morehouse, LA | 95 | 98 | 19% | −35% (−56 to −8) | −11% | — |
| Sunflower, MS | 94 | 95 | 20% | −34% (−51 to −11) | −4% | — |
| Franklin, LA | 94 | 100 | 19% | −34% (−54 to −8) | −9% | — |
| Holmes, MS | 94 | 88 | 25% | −31% (−51 to −14) | +6% | — |

## 4.5 New Jersey

New Jersey grows about 64,000 acres of grain corn, led by Salem, Warren and Hunterdon counties. Its projected climate losses by mid-century under moderate emissions are a median of −12% across counties (−5.5% in Sussex to −17% in Gloucester), smaller than in the Delta. The overlap is highest in the southwest. In Salem County (16,141 acres, 12% food insecure), climate alone cuts yields by 15% (climate-model range 11–22%): extreme heat costs 18%, the longer warm season gives back 4%, and rain, planting and pests together change yields by under 1%. The state's technology trend of 1.67 bushels per acre per year would lift the trend yield from 160 bushels per acre in 2025 to 203 by mid-century, so the combined projection is 172 bushels per acre (models 158–181), about 7% above today. Cumberland County (4,580 acres, 13% food insecure) loses 12% to climate and nets +13%. The urban counties with the highest food insecurity (Essex, Hudson, Passaic) grow no corn, so their risk from corn is not local. This is a reminder that the overlap score measures farm-economy exposure, not the food supply.

## 4.6 New finding: stress barely reshuffles the best hybrids

**Rankings are largely preserved.** The genetic correlation between a hybrid's yield in low-stress and high-stress environments was **r_g = 0.94 (95% CI 0.91–0.98)** (Figure 9A). Random splits of environments gave a median r_g of 1.00 (95% range 0.96–1.04), so the estimator is unbiased when the split means nothing, and the stress split is lower than 99% of random splits (one-sided p = 0.01; Figure 9B). However, the odd-versus-even-year split, which has nothing to do with stress, gave an even lower r_g of 0.90. Putting a hybrid's two groups of trials in different years (different seed lots, tester sets and management) re-ranks hybrids at least as much as stress does. The fairer comparison is within a year. Within years, the stress r_g was 0.95 (0.91–0.99) against a within-year placebo median of 1.02 (95% range 0.96–1.07; one-sided p = 0.04). So stress does cause some re-ranking, but only a little: the genetic rankings under low and high stress are almost the same.

**The result is robust** (Figure 9C, Table 4). All nine variants gave r_g between 0.90 and 0.98, and leaving out any one year gave 0.94–0.97. Heat-based splits re-ranked hybrids slightly more (0.93) than water-deficit splits (0.98), and the most extreme comparison, bottom versus top third of stress, gave the lowest value (0.90).

![**Figure 9.** (A) Each hybrid's yield relative to the trial average in low-stress versus high-stress environments. (B) The stress split's genetic correlation compared with 200 random splits and with an odd/even-year split. (C) Genetic correlation under nine analysis variants, with 95% bootstrap intervals.](../figures/phase13_tradeoff.png)

<div class="table-caption">**Table 4.** Genetic correlation (r_g) between low- and high-stress environments under different choices. *n* = hybrids (or hybrid-years) analyzed.</div>

| Analysis variant | *n* | r_g | 95% CI |
|---|---|---|---|
| Main: stress index, median split | 3,144 | 0.94 | 0.91–0.98 |
| Extreme terciles of stress | 2,180 | 0.90 | 0.84–0.96 |
| Rain-fed, non-managed trials only | 2,937 | 0.97 | 0.93–1.01 |
| First principal component of features | 3,034 | 0.97 | 0.93–1.01 |
| Heat features only | 3,080 | 0.93 | 0.90–0.96 |
| Water deficit only | 3,563 | 0.98 | 0.95–1.02 |
| Classic: low vs high environment-mean yield | 3,355 | 0.96 | 0.92–0.99 |
| Within-year (hybrid-year units) | 7,185 | 0.95 | 0.91–0.99 |
| Stricter minimum (≥ 8 environments per class) | 1,646 | 0.96 | 0.93–0.98 |
| *Placebo: odd vs even years* | 3,079 | *0.90* | *0.86–0.93* |

**Top hybrids stay near the top.** The 314 hybrids in the top 10% on one half of their low-stress trials were 0.99 Mg/ha above average on the other, independent half, and 0.89 Mg/ha above average under high stress. They kept **89% of their advantage** (95% CI 79–101%) and ranked, on average, at the 78th percentile under high stress.

**There is almost no trade-off.** With yield level and stress slope estimated from separate halves of the data (4,268 hybrids), their correlation was **r = −0.07** (approximately −0.10 to −0.04). Higher-yielding hybrids lose very slightly more under stress, but this explains less than 1% of the variation among hybrids.

**The value of stability grows with warming.** The reliability-corrected SD of hybrid yield level is 0.77 Mg/ha. The SD of true stress slopes is between 0.20 (implied by the within-year r_g) and 0.33 (Finlay–Wilkinson) Mg/ha per stress unit. Combined with the median projected stress increase in corn counties, a hybrid one SD better in stress response is worth 14–24% as much as one that is one SD better in yield potential by mid-century under moderate emissions. That rises to 19–33% at mid-century under high emissions, 23–39% by late century under moderate emissions, and 48–83% by late century under high emissions (Figure 10). Stability would match yield potential in value only if stress rose by 2.3–4.0 units, more than the median projection in every scenario.

![**Figure 10.** How much a one-SD better stress response is worth, as a percentage of the worth of a one-SD higher yield potential, for the median projected stress increase in corn counties. Dark bars use the lower slope-spread estimate; light bars the upper.](../figures/phase13_stability_value.png){width=56%}

## 4.7 Side checks

**The trial index understates heat losses; it does not overstate them.** In the trials, the pooled slope of environment mean yield on the stress index is −1.01 Mg/ha per unit (SE 0.20). Within sites it is smaller: −0.38 (SE 0.25, p = 0.13) with site fixed effects and −0.58 (SE 0.25, p = 0.02) with site and year fixed effects. An earlier version of this paper concluded from this that the trial-based losses might be overstated, by about half. The farm-yield model (Section 4.3) reverses that conclusion. Measured year to year within the same counties, with extreme heat from daily temperatures, yields respond more strongly to warming, and the projected losses are about twice the trial-based ones. The within-site trial slope is weak because the monthly stress index is a blunt measure of heat, not because yields are insensitive to heat.

**Exposure and food access are linked only between regions.** Nationally, counties with larger projected losses have a higher share of low-income residents far from supermarkets (Spearman ρ = 0.27 at mid-century under moderate emissions). Within states, though, the correlation is only 0.07, and it is about zero at late century under high emissions. The national pattern reflects geography: rural Plains counties are both far from supermarkets and in the fastest-warming corn areas. It is not evidence that the most exposed counties within a state have worse access. Projected loss is not consistently related to food insecurity itself (ρ between −0.16 and 0.20 depending on scenario). The same holds with the farm-yield losses: within states the correlation with low access is 0.09 at mid-century under moderate emissions and 0.07 at late century under high emissions.

# 5. Discussion

**What the pipeline shows.** A single, open pipeline can connect SNPs to county reports. Genomic prediction works for new hybrids at the accuracy typical of G2F studies, and the G×E term helps a little when the environment is known. It does not help for new environments, because the environment mean itself is hard to predict from weather summaries. Climate change is a large drag on corn yields, mainly through extreme heat, but over the next few decades, steady improvement in seed and farming can outpace it under moderate emissions. Under high emissions by late century it cannot. The national map points to the lower Mississippi Delta as the region where corn's climate exposure and household food insecurity most overlap. It is also where the projected climate losses are among the largest and where even the technology trend leaves most counties below today's yields by mid-century. That is consistent with the Delta's long-standing poverty and its large corn acreage. In New Jersey, the southwest, especially Salem and Cumberland counties, is where local action on both farm resilience and food access would overlap.

**What the new finding means.** Breeders have long debated whether yield potential and stress tolerance trade off. Classic stability analyses often find that high-yielding varieties respond more strongly to environment quality (Eberhart and Russell 1966), and Lobell et al. (2014) found that U.S. corn has become more sensitive to drought as yields rose over decades. In the G2F hybrids, measured with a heat-and-drought index that can be carried into county projections, I find only a very weak trade-off (r = −0.07). That is in the same direction as Lobell et al., but small. Hybrid rankings in low- and high-stress environments are nearly the same (r_g ≈ 0.95). Practically, this means three things. First, the hybrids that yield best today are mostly still the best under the stress expected by mid-century, so choosing for yield already captures most of the benefit. Second, the projections do not depend much on hybrid-specific stress responses, which supports using a common climate response for all corn plus a hybrid's yield level. Third, the relative value of breeding specifically for stress response grows with warming, approaching parity with yield potential by the late century under high emissions. That argues for building stress-response information into selection now, even though it pays off mostly later.

**How new is this?** Genetic correlations across environments are an old idea (Falconer 1952; Burdon 1977), and G×E in maize has been studied for decades, including in G2F. I did not find a published estimate of the genetic correlation between low- and high-stress environments for the full 2014–2024 G2F hybrid set using a stress index portable to county climate projections, or a translation of that correlation into the projected value of stability under CMIP6 scenarios. To my knowledge, that combination is new to this project, but other researchers may have reported similar numbers that I missed. The underlying idea, that yield and stability are mostly independent in elite maize, will not surprise breeders. The contribution is a careful estimate with placebos and robustness checks, on public data, linked to future climate.

# 6. Limitations

- **The trials are not farmers' fields.** G2F hybrids are experimental test crosses grown at research stations with good management. Commercial hybrids, on-farm management and extreme droughts outside the trial range may behave differently.
- **The stress range is limited.** The new finding holds within the stress range covered by the trials. The extreme-tercile comparison gave the lowest correlation (0.90), so re-ranking may grow under more extreme stress than the trials saw. By late century under high emissions, 39% of counties fall outside that range and are not projected.
- **The trial stress index is coarse.** It is built from monthly climate means so it can be used for counties. It misses short heat waves and soil water storage, and it implies about half the climate loss that the farm-yield model finds (Section 4.7). The value-of-stability numbers in Section 4.6 are in trial-index units and may understate how fast stress rises.
- **The technology trend is an extrapolation.** It assumes yields keep rising by the same number of bushels per acre each year for 25 to 60 years. The net projections, especially late century, depend heavily on that assumption.
- **One heat response for every county.** The farm-yield model uses a single national coefficient for extreme heat. Farmers may also adapt to lasting warming more than year-to-year swings show, although long-run studies find little such adaptation so far (Burke and Emerick 2016).
- **Pests are only a proxy.** There is no national county record of pest damage, so warmer winters stand in for pest pressure; its effect was not significant. Published estimates of insect losses under warming are larger (Deutsch et al. 2018) and are not included.
- **Year effects are confounded with stress.** The odd/even-year placebo showed that changing years alone re-ranks hybrids. The within-year analysis addresses this but has less data (p = 0.04 against its placebo), and that placebo was added after the first results were seen.
- **No CO₂ effects.** CO₂ fertilization is not modelled. Earlier planting with spring warming is included, but other adaptations, such as new hybrids bred for heat, are counted only through the general technology trend.
- **Marker density is low.** With 2,243 SNPs, the genome scan could only detect large-effect loci. A denser panel might find stability loci.
- **The food data are snapshots.** Food insecurity is a 2022 model-based estimate, and food access is from 2019. The overlap score says nothing about whether local corn feeds local people; most field corn becomes feed, ethanol or exports.
- **Climate-model choice.** Six models were used, and one high-sensitivity model was skipped for lack of precipitation data. Intervals reflect model spread but not uncertainty in the yield coefficients or the trend.

# 7. Conclusion

Resilient Roots joins corn genomics, climate projections and food-insecurity data in one open pipeline, a public web map and plain-English county reports. Using 26 years of county farm yields, it finds that each degree-day above 29 °C costs about 0.55% of corn yield, so climate change alone would cut U.S. corn yields by about 13% by mid-century under moderate emissions and 56% by late century under high emissions. A continuing technology trend more than offsets the mid-century loss under moderate emissions (net +12%), but not the late-century loss under high emissions (net −24%). It identifies the lower Mississippi Delta, and Salem and Cumberland counties in New Jersey, as places where climate risk to corn and food insecurity overlap. Its new result is that heat and drought stress barely reshuffle the best hybrids: high-yielding hybrids mostly stay high-yielding under stress, with almost no trade-off between yield and stability. A better stress response is worth less than higher yield potential under the climate expected by mid-century, but its value more than triples by late century under high emissions. Next steps are denser genotypes for the genome scan, a trial stress index built from daily heat like the farm-yield model, county-specific heat responses, and feedback on the county reports from readers outside science.

# Code and data availability

All code, tests and the decision log are at github.com/rahulk462/FoodInsecurity. The farm-yield model and technology trend run with `rr-run --crop corn --step trend` (results in `data/processed/corn/trend/trend_report.json`). The analysis in Section 3.8 runs with `rr-run --crop corn --step tradeoff` and writes all numbers in Section 4.6 to `data/processed/corn/discovery/tradeoff_report.json`. Source data are public (see Section 2).

# References

<div class="refs">

Burdon, R. D. (1977). Genetic correlation as a concept for studying genotype–environment interaction in forest tree breeding. *Silvae Genetica*, 26, 168–175.

Burke, M., & Emerick, K. (2016). Adaptation to climate change: evidence from US agriculture. *American Economic Journal: Economic Policy*, 8(3), 106–140.

County Health Rankings & Roadmaps (2025). *2025 County Health Rankings national data* (food insecurity measure from Feeding America, Map the Meal Gap). University of Wisconsin Population Health Institute.

Deutsch, C. A., Tewksbury, J. J., Tigchelaar, M., Battisti, D. S., Merrill, S. C., Huey, R. B., & Naylor, R. L. (2018). Increase in crop losses to insect pests in a warming climate. *Science*, 361, 916–919.

Durre, I., Arguez, A., Schreck, C. J., Squires, M. F., & Vose, R. S. (2022). Daily high-resolution temperature and precipitation fields for the contiguous United States from 1951 to present. *Journal of Atmospheric and Oceanic Technology*, 39, 1837–1855.

Eberhart, S. A., & Russell, W. A. (1966). Stability parameters for comparing varieties. *Crop Science*, 6, 36–40.

Falconer, D. S. (1952). The problem of environment and selection. *The American Naturalist*, 86, 293–298.

Finlay, K. W., & Wilkinson, G. N. (1963). The analysis of adaptation in a plant-breeding programme. *Australian Journal of Agricultural Research*, 14, 742–754.

Genomes to Fields Initiative (2025). *G2F Genotype by Environment Prediction Competition 2025 data release*. CyVerse Data Commons. DOI 10.25739/78mn-4394.

Hufford, M. B., et al. (2021). De novo assembly, annotation, and comparative analysis of 26 diverse maize genomes. *Science*, 373, 655–662.

Jarquín, D., et al. (2014). A reaction norm model for genomic selection using high-dimensional genomic and environmental data. *Theoretical and Applied Genetics*, 127, 595–607.

Kang, H. M., et al. (2010). Variance component model to account for sample structure in genome-wide association studies. *Nature Genetics*, 42, 348–354.

Lobell, D. B., Roberts, M. J., Schlenker, W., Braun, N., Little, B. B., Rejesus, R. M., & Hammer, G. L. (2014). Greater sensitivity to drought accompanies maize yield increase in the U.S. Midwest. *Science*, 344, 516–519.

McFarland, B. A., et al. (2020). Maize genomes to fields (G2F): 2014–2017 field seasons: genotype, phenotype, climatic, soil, and inbred ear image datasets. *BMC Research Notes*, 13, 71.

Pierce, D. W., Cayan, D. R., Feldman, D. R., & Risser, M. D. (2023). Future increases in North American extreme precipitation in CMIP6 downscaled with LOCA. *Journal of Hydrometeorology*, 24, 951–975.

Rabbitt, M. P., Hales, L. J., Burke, M. P., & Coleman-Jensen, A. (2023). *Household food security in the United States in 2022* (ERR-325). USDA Economic Research Service.

Rhone, A., Ver Ploeg, M., Dicken, C., Williams, R., & Breneman, V. (2017). *Low-income and low-supermarket-access census tracts, 2010–2015* (EIB-165). USDA Economic Research Service.

Schlenker, W., & Roberts, M. J. (2009). Nonlinear temperature effects indicate severe damages to U.S. crop yields under climate change. *Proceedings of the National Academy of Sciences*, 106, 15594–15598.

USDA National Agricultural Statistics Service (2026). *Quick Stats: county corn for grain, area harvested and yield, 2000–2025; Crop Progress, corn planted by state, 2000–2025; Census of Agriculture 2017 and 2022*.

VanRaden, P. M. (2008). Efficient methods to compute genomic predictions. *Journal of Dairy Science*, 91, 4414–4423.

Zhao, C., et al. (2017). Temperature increase reduces global yields of major crops in four independent estimates. *Proceedings of the National Academy of Sciences*, 114, 9326–9331.

</div>
