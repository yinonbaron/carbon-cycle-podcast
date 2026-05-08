#!/usr/bin/env python3
"""
Generate script.md from papers.json as a dual-host alternating podcast script.

Two co-hosts (A and B) trade off papers and add substantive conversational
context (implications, caveats, connections to other papers in the episode).
Each paper segment is a 6-turn dialogue averaging ~480-600 words; with 18
papers plus a sizeable intro and outro that lands the show in the 55-65 min
range when rendered with Piper medium voices (~140 wpm).
"""

from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent
PAPERS = ROOT / "papers.json"
OUT = ROOT / "script.md"


# Per-paper extended dialogue. Each entry contributes 4 extra turns beyond
# the basic intro+finding skeleton, covering: methodology, implication,
# caveat / connection to literature, and a wrap line. These are hand-written
# per paper so the dialogue actually says something.
# Per-paper "broader-context" close lines, indexed by slug. These fill the
# final turn after the handoff prompt, giving the closing speaker something
# substantive to say about how the paper sits in the wider literature.
BROADER: dict[str, str] = {
    "ants-soil-engineers": "It connects to a small but growing body of work on soil engineers — earthworms, termites, ants — and forces the soil-carbon community to take animal-mediated processes seriously. The next question is whether ant declines under intensification and pesticide pressure are themselves changing soil-carbon trends in agroecosystems. That is a hypothesis you could test with paired chronosequences.",
    "wildfire-coarse-black-carbon": "The bigger picture is that aerosol observation networks are still catching up with what wildfire smoke actually contains. Brown carbon, organic aerosol coatings, coarse-mode black carbon — every few years a new component gets pulled into the radiative budget. Expect this paper to feed into the next round of CMIP scenarios for short-lived climate forcers.",
    "biogeochemistry-tundra-synthesis": "The community has been moving toward better representation of disturbance and herbivory in land-surface models for a while; this paper makes the case that those efforts deserve more priority. The follow-up question is whether the resulting flux variability is large enough to flip pan-Arctic carbon-balance projections — and that is genuinely uncertain.",
    "non-co2-ghg-pathways": "It threads into the IPCC AR7 cycle and into the methane-pledge politics. The technical message is clear; the political message is harder. Expect the next eighteen months to focus on whether countries can deliver methane cuts at the speed the temperature math requires.",
    "drought-tropical-cyclone-compound": "Compound-event statistics are a young field, and this is one of the more careful applications of it to ecosystem carbon. The follow-on work will be reanalysis-driven attribution of recent landfalls plus better representation of pre-storm canopy water status in vegetation models.",
    "antarctic-intermediate-water-mid-brunhes": "It feeds into a much wider rethinking of how the Southern Ocean controlled past CO₂. The next set of cores from the South Pacific gyre region should help close the loop on how AAIW and Antarctic Bottom Water co-varied across these transitions.",
    "amoc-collapse-southern-ocean-carbon": "The tipping-point literature has historically focused on temperature and ice-sheet consequences. This paper says you also need to count the carbon outgassing, and that the centuries-long timescale matters for what counts as a committed warming. CMIP7 is where this will land in earnest.",
    "amazon-drought-heat-threat": "It joins the now-substantial set of post-2023 Amazon papers — Botía's earlier source-flip paper, the river old-carbon work, the deforestation papers — that together are reframing how we think about Amazonian carbon under compound stress. The integration step now is critical.",
    "old-trees-prioritise-reserves": "It will fold into ongoing debates about carbon allocation in earth-system models, and into mortality-prediction frameworks that try to read NSC as a stress indicator. There is a real opportunity here to ground-truth allocation schemes against multi-decadal NSC time series.",
    "drought-gpp-direct-and-legacy": "It tightens the bounds on a number that synthesis after synthesis had left blurry. The remaining open question is whether legacy effects are biome-specific in a way that washes out in the global mean — and the early indications are that yes, the tropics behave differently.",
    "particulate-organic-carbon-hotspots": "It is a great example of the partitioning revolution in soil-carbon science. The next decade will be about turning POC versus MAOC vulnerability into the working currency of soil-carbon projections, and this paper is one of the maps we will be using.",
    "drylands-soc-radiocarbon-age": "It puts a hard number on the slow-pool age that drylands' carbon-cycle community has been working with somewhat qualitatively. The follow-up will be radiocarbon-on-respiration measurements at finer temporal resolution to actually catch slow-pool activation if and when it happens.",
    "river-co2-gas-transfer-bias": "Together with the old-carbon routing paper later in this episode, it makes inland waters one of this week's central revisions. The Global Carbon Budget process will need to absorb both. The honest message is that the inland-water term is moving and will be moving for the next several budget releases.",
    "phytoplankton-metabolites-marine-carbon": "It is part of the broader move toward chemistry- and organism-resolved biogeochemistry — what people sometimes call meta-metabolomics. The marine-microbiology community has been pushing this hard, and it is finally starting to inform the carbon-pump conversation.",
    "ocean-c-p-decoupled": "Paleo-proxy and modern-ocean modellers will both have to absorb this. The follow-up will be biome-specific residence-time estimates, since the global mean is hiding important regional structure between gyres, upwelling zones, and high-latitude waters.",
    "reforestation-temperature-outcomes": "It is a useful upper bound for the role reforestation can play in temperature targets, and it strengthens the case that reforestation is a complement to deep mitigation, not a substitute. The political and biodiversity trade-offs are still where the action is.",
    "npp-soc-uncertainty-land-use": "The whole‐model-spread attribution literature has been growing fast, and this is a clean addition. The actionable next step is constraining future NPP — better photosynthesis schemes, better stomatal models, better CO₂-fertilisation parametrisations — and that work is happening in parallel.",
    "old-river-carbon-routing": "Combined with the gas-transfer-velocity paper, this is the week that rivers became, formally, a first-class carbon-cycle actor. The pre-aged fraction is the new constraint that paleo soil-erosion and weathering work will need to explain. It is a big change of frame.",
    "microplastics-radiative-forcing": "It opens a new front in short-lived climate forcer accounting, alongside black carbon, brown carbon, and organic aerosol. The hard policy question is what regulatory levers actually exist for atmospheric microplastics, since they originate from product use and disposal patterns at planetary scale.",
    "greenland-subglacial-methane": "It is a paleoclimate paper with present-day implications. The mid-Holocene retreat reconstruction tightens the boundary on how dynamic the GIS has been, and that feeds into committed-loss estimates for the centuries ahead. The methane itself is a side effect; the bigger story is the ice.",
    "soc-fertilisation-divergent-pathways": "It refines a long-running debate about whether organic amendments are unambiguously better for soil carbon. The honest answer is they store more carbon in different chemical forms, which respond differently to disturbance. Policy and farm-management practice will need to absorb the nuance.",
    "redd-plus-causal-impact": "It is going to flow into the ongoing reform of voluntary carbon markets — into the Integrity Council for the Voluntary Carbon Market and into national accounting frameworks. The discipline of ex-post causal-impact certification is now table stakes.",
    "transpiration-photosynthesis-temperature": "It joins the broader literature showing that the land carbon and water cycles are decoupling under warming. The implication for water-use efficiency projections, and for biome shifts, is significant and is being actively integrated into vegetation models right now.",
    "tropical-offsets-overcrediting": "Together with the Nature Ecology and Evolution paper from earlier, the message to the offsets community is consistent. Real but partial gains, persistent over-crediting, and a need for transparent counterfactual methods. Expect registries to respond — slowly, but they will respond.",
}


DIALOGUE: dict[str, dict[str, str]] = {
    "ants-soil-engineers": {
        "method": "What is interesting is the breadth of evidence. They're synthesising hundreds of paired observations from sites all over the world, controlling for ant presence versus absence, and resolving the response by ant species, by nesting strategy — so mound-builders versus subterranean nesters — and by climate zone. So this isn't one site reading; it is a structural look at when and where ant engineering matters.",
        "implication": "And the implication is that biotic engineers have a non-trivial role in soil-carbon accounting that most large-scale models simply ignore. Twenty-two percent more storage and eighty-four percent more emissions is not a rounding error. If your soil-carbon module assumes a homogeneous microbial decomposition rate, you are missing a real driver of spatial variability.",
        "caveat": "The caveat I'd flag is that meta-analyses depend on which studies got published, which is biased toward effects, and on which sites the ant-presence comparisons were even possible. So I'd treat the magnitudes as upper bounds. But the qualitative direction — that ant-modified soils respire faster and store more carbon — looks robust.",
        "wrap": "It is also a reminder that the soil-carbon community has been edging toward including animal effects for years. Earthworms, termites, ants — these are the headline soil engineers, and their effects compound. Expect to see a wave of follow-up modelling work that tries to bring this in.",
    },
    "wildfire-coarse-black-carbon": {
        "method": "The classic instrument here is the single-particle soot photometer flown on research aircraft. It detects black-carbon-containing particles in a particular size window, typically up to about half a micron in diameter. The Deng team show, with paired airborne and ground-based instruments, that wildfire smoke produces enough larger refractory black carbon outside that window to add a substantial chunk of mass that the standard SP2 simply does not see.",
        "implication": "And black carbon's radiative forcing matters because, gram for gram, it is one of the strongest absorbers in the atmosphere. So a twenty percent under-count translates pretty directly into an under-estimate of the warming effect of wildfire smoke. That has implications for short-lived climate forcer inventories, for emissions factors used in chemistry-transport models, and for how we attribute regional warming during big fire years.",
        "caveat": "Now, ‘up to twenty percent’ is the upper end. The mass fraction in the coarse mode varies by fire type, by combustion phase, and by how aged the smoke is when you measure it. So we shouldn't over-extrapolate from a few field campaigns. But the message that aircraft-only estimates are biased low is hard to argue with.",
        "wrap": "This is one of those papers where a measurement-technique correction reshapes a flux number, much like the river paper later in this episode. Both are about boundaries: where do we draw the line between ‘in the inventory’ and ‘out of the inventory,’ and what do we do when that line moves.",
    },
    "biogeochemistry-tundra-synthesis": {
        "method": "It is a synthesis-and-emerging-ideas paper, so it is more conceptual than a single-site study. They marshal observational records, exclosure experiments, and disturbance-recovery chronosequences to argue that grazer pressure — caribou, muskox, geese — and pulse disturbances like fire and permafrost slumps are flipping plant community composition in ways that net ecosystem exchange responds to directly.",
        "implication": "The implication for our community is that the variance we keep seeing across tundra flux towers isn't just measurement noise or interannual climate. It is structural — driven by which plants are actually there. Two sites with the same temperature record can have opposite NEE signs depending on whether shrubs or graminoids dominate, and that depends on browsing intensity and disturbance history.",
        "caveat": "I would temper that with: it is hard to attribute composition change cleanly to herbivory versus warming versus moisture. A lot of the trends co-vary. So the question of whether herbivory is a first-order driver in its own right, or a multiplier on the warming response, is still open.",
        "wrap": "But it is a useful reframe. If we want better tundra carbon predictions we probably need better plant-community submodels and better disturbance representation, not another half-degree of resolution on the temperature forcing.",
    },
    "non-co2-ghg-pathways": {
        "method": "It is a perspective grounded in integrated assessment scenarios. They walk through what happens to twenty-fifty and twenty-one-hundred temperature trajectories under different combinations of CO₂ and non-CO₂ mitigation, and they break out methane, nitrous oxide, and the F-gases separately because each has a different lifetime profile and a different source landscape.",
        "implication": "The headline implication is that without aggressive non-CO₂ cuts you cannot stabilise temperature near one-and-a-half degrees, full stop. Methane in particular is doing more of the near-term warming than the carbon community sometimes acknowledges. And because methane has a short atmospheric lifetime, cuts buy you fast benefits — which makes it the lowest-hanging fruit politically and ecologically.",
        "caveat": "The political part is the rub, of course. Methane sits inside agriculture, fossil-fuel infrastructure, and waste — three sectors with very different mitigation politics. The piece's main contribution, I think, is to refuse to let those distributional issues remain implicit. They are the binding constraint, and naming them changes the policy conversation.",
        "wrap": "And it lines up with the river-CO₂ revision later in this show. Both are about which fluxes we have been quietly under-counting or under-prioritising. Once they get on the policy radar, the integrated picture changes.",
    },
    "drought-tropical-cyclone-compound": {
        "method": "They use a combination of remote sensing of vegetation greenness, eddy-covariance NEE measurements, and case studies of recent landfalls — including events in the Caribbean, the Gulf, and southeast Asia — to ask: when a cyclone hits a region that has been in drought, what does the carbon response look like compared to a non-drought baseline.",
        "implication": "And the answer is that drought legacy can both attenuate and amplify cyclone impacts depending on the canopy state. A drought-stressed canopy is more vulnerable to wind throw, but it is also less productive going in, so the carbon delta is smaller. The interesting cases are the ones where post-cyclone recovery flips depending on how primed the soil and root systems were by drought.",
        "caveat": "The challenge is that compound-event statistics are inherently sample-poor. There just aren't that many drought-then-cyclone events in the modern flux record. So the quantitative coefficients here come with wide bars. But the qualitative point — that single-hazard impact accounting under-predicts compound-event carbon consequences — is well supported.",
        "wrap": "It also pairs with the Amazon paper. Both are saying that compound stress, not single-hazard stress, is what we should be projecting. And our existing frameworks aren't really set up for that.",
    },
    "antarctic-intermediate-water-mid-brunhes": {
        "method": "Multiproxy reconstruction means several geochemical tracers in one record — typically planktic and benthic foraminiferal isotopes, trace metals like neodymium for water-mass provenance, and biomarker proxies for surface temperature. They drill in the Pacific sector of the Southern Ocean, which has been data-poor for this interval, and reconstruct intermediate-water conditions over six hundred thousand years.",
        "implication": "The big idea is that the Mid-Brunhes Event — the climate transition around four hundred thousand years ago, after which interglacials got warmer — is partly an intermediate-water story. Pre-Mid-Brunhes intermediate water was colder, fresher, and stratified more strongly with surface waters. That promoted greater CO₂ uptake. After the transition, freshwater input from icebergs declined, AAIW warmed and salinified, and its CO₂-sequestering capacity dropped.",
        "caveat": "Causation versus coincidence is always the question for paleo. Could the intermediate-water shift be a downstream consequence of something happening at the surface or in the deep ocean rather than a driver? They make a careful argument it is at least co-equal in importance with bottom-water processes, but the deep ocean is still doing meaningful work in their framework.",
        "wrap": "What I take away is that intermediate waters deserve more attention in glacial-CO₂ stories than they have historically received. They are the conveyor between surface and deep, and small changes in their volume and properties move a lot of carbon.",
    },
    "amoc-collapse-southern-ocean-carbon": {
        "method": "Coupled Earth-system-model experiments where they impose freshwater forcing in the North Atlantic to collapse AMOC, then track the global carbon cycle response over centuries. They isolate the Southern Ocean term and decompose it into solubility, biological, and circulation components.",
        "implication": "The result is striking: an AMOC shutdown converts the Southern Ocean from a carbon sink into a long-term carbon source, releasing dissolved inorganic carbon that has been stored for centuries. The associated extra warming amounts to about zero point two degrees Celsius globally, on top of whatever caused the shutdown. That is a previously underappreciated tipping-point feedback connecting circulation collapse to ocean carbon outgassing.",
        "caveat": "Of course, AMOC collapse itself is a low-likelihood, high-impact scenario, and these are model results — not observations. The magnitude of the carbon release depends on the model's biological pump representation and on the rate of collapse. But the sign is robust, and the order-of-magnitude — tenths of a degree, not hundredths — is consistent across the experiments.",
        "wrap": "It is one of those papers that tells you the ocean carbon system is more coupled to circulation than the steady-state budgets suggest. Push the circulation hard enough and the carbon storage you thought was robust becomes mobile.",
    },
    "amazon-drought-heat-threat": {
        "method": "They combine satellite solar-induced fluorescence — which is a proxy for photosynthesis — eddy-covariance fluxes from the Amazon Tall Tower Observatory, atmospheric CO₂ inversions, and dynamic global vegetation models. Five different observational and modelling streams converging on the same question: how often does the basin flip into source mode under compound drought-heat extremes, and what is driving the flip.",
        "implication": "And the answer is more often, and for longer. Building on the bombshell result that the Amazon flipped to a net carbon source during the 2023 drought, this paper projects that pattern forward. Crucially, suppressed photosynthesis — not fire — is the dominant driver. So the Amazon carbon-sink risk is fundamentally a productivity problem under compound drought-heat, not a deforestation-and-burn problem in the classic sense.",
        "caveat": "Future projections depend on emissions scenarios and on how realistic the DGVMs are at simulating tropical canopy water-stress responses, which is genuinely a weakness across the model ensemble. So the central estimate is probably right in direction, less certain in magnitude.",
        "wrap": "But the policy implication is hard. If the dominant control on Amazon source years is photosynthesis suppression by compound drought-heat, then deforestation policy alone — necessary as it is — does not solve the problem. You need climate mitigation to keep the basin a sink.",
    },
    "old-trees-prioritise-reserves": {
        "method": "Long-term measurements of non-structural carbohydrates — sugars and starch — in trees of different ages, paired with assessments of hydraulic efficiency and assimilation. They essentially track how the carbon balance shifts as a tree gets large and old.",
        "implication": "The headline is that as hydraulic efficiency and assimilation decline with age, NSC reserves stay remarkably stable. The interpretation is that old trees actively prioritise stored carbon over new growth — they are hedging against carbon starvation during stress events. So when you see growth slowing in a big tree, it is not necessarily a sign of impending carbon depletion. It might be deliberate buffering.",
        "caveat": "The flip side is that ‘stable NSC’ doesn't mean ‘healthy’ — you can keep reserves stable right up until the year you can't, and then mortality is catastrophic. So I would not interpret this as good news about old-forest resilience. It is more nuanced than that.",
        "wrap": "It also intersects with allocation models. Most of them assume growth and reserves trade off in fixed ratios. This paper says no, the priority shifts with age. Modelers have some homework.",
    },
    "drought-gpp-direct-and-legacy": {
        "method": "They use machine-learning attribution applied to a global eddy-covariance and satellite GPP record, separating the direct year-of-drought effect from the legacy effect over the following four years. Four years is the longest legacy window any of these analyses have credibly resolved to date.",
        "implication": "The direct effect is a clean six-percent-per-year GPP decrease. The four-year legacy effect is overall weaker and not statistically significant. That is sharper than prior synthesis work, which had often blurred direct and legacy responses together. It tells us that, on average, the terrestrial carbon sink rebounds faster than the alarming case studies suggested.",
        "caveat": "I would temper that with: averages hide regional structure. There are biomes — tropical rainforest, in particular — where legacy effects may be larger and more persistent than the global mean. So this is a constraint on the global average, not an all-clear at the regional level.",
        "wrap": "It also pairs with the compound drought-cyclone paper from earlier — the legacy is what determines how the next disturbance lands. Even when the legacy is statistically weak in the global mean, it can be decisive locally.",
    },
    "particulate-organic-carbon-hotspots": {
        "method": "They compile more than three thousand topsoil profiles from six continents, partition each profile into particulate organic carbon and mineral-associated organic carbon, and project changes to twenty-one-hundred under a high-emissions scenario using a constrained set of Earth system models.",
        "implication": "And the message is geographically sharp. High-latitude soils — boreal and tundra — are the hotspots. Within those soils, the particulate organic carbon pool is the temperature-sensitive one and is doing most of the projected loss. They estimate POC could account for about eighty-one percent of total soil-organic-carbon loss by twenty-one-hundred under high emissions.",
        "caveat": "Whether the POC-MAOC partitioning of these soils is accurate at the global level is something the soil-carbon community is still debating. If MAOC is more vulnerable than current models assume, the geography of the loss could shift. So treat the partitioning as a falsifiable hypothesis, not a settled fact.",
        "wrap": "Even with that caveat, this is a useful map of where to focus monitoring. If you wanted one place to put a new soil-carbon flux tower, this paper basically tells you where.",
    },
    "drylands-soc-radiocarbon-age": {
        "method": "Radiocarbon dating of bulk soil organic carbon and of CO₂ respired from soil, at ninety-seven dryland sites across six continents. Radiocarbon is the gold standard for soil carbon turnover because it directly tells you how long the carbon has been out of contact with the atmosphere.",
        "implication": "The numbers are striking. Bulk SOC has a mean radiocarbon age of about twenty-one hundred years. The CO₂ respired from these soils averages around five hundred and twenty years old. That decoupling tells you drylands are cycling a thin, fast veneer of recent carbon while sitting on a much older, slower pool. The fast pool is what drives flux variability; the slow pool is what represents the storage at risk.",
        "caveat": "The assumption that ‘old’ equals ‘safe’ is exactly the assumption this paper challenges. If warming activates the slower pool — and there is reason to think it could — the loss potential is large. So the take-home isn't reassuring in the way you might initially read it.",
        "wrap": "Drylands cover about forty percent of Earth's land surface. Quantifying the age structure of their soil carbon at this resolution is a real contribution. It pairs nicely with the high-latitude POC paper — together they sketch the global geography of soil-carbon vulnerability.",
    },
    "river-co2-gas-transfer-bias": {
        "method": "They re-examine the empirical models that translate measured river turbulence and surface roughness into a gas-transfer velocity, k. Specifically, they argue these models are biased at high submergence, meaning when the water column is deep relative to roughness elements. They re-derive k using a more physically grounded scheme and re-aggregate global river CO₂ emissions.",
        "implication": "The result is that global river CO₂ emissions come out lower than the long-standing estimate, and the uncertainty bars get wider. The biggest revisions are in the world's largest rivers — Amazon, Congo, Yangtze — exactly where the previous models were extrapolating furthest from the data they were calibrated on.",
        "caveat": "‘Lower and more uncertain’ is a tough message. It means the inland-water term in the Global Carbon Budget needs to move and we don't yet know exactly where it lands. So expect the next GCB to have wider error bars on rivers, not narrower.",
        "wrap": "This is a great example of a measurement-technique correction reshaping a flux number. Like the wildfire black-carbon paper from earlier, the boundary moved. The community will absorb it and move on, but it changes the closure problem on the global carbon budget for a while.",
    },
    "phytoplankton-metabolites-marine-carbon": {
        "method": "They combine high-resolution mass spectrometry of seawater with cultures of taxonomically diverse phytoplankton, building a chemical inventory of what these organisms release as dissolved organic carbon. Then they map that chemistry against the microbial communities that consume it.",
        "implication": "And the finding is that small molecules released by phytoplankton account for more than twenty percent of released dissolved organic carbon. In some cases those small molecules likely support a sizable fraction of global ocean microbial metabolism. So the surface-ocean carbon pump isn't just particles falling out — it is a chemical conversation between primary producers and the microbial community above the thermocline.",
        "caveat": "Generalising from culture experiments to the open ocean always involves a leap. Real phytoplankton communities are mixed, light-limited, nutrient-limited, and grazed in ways that culture work simplifies. So the molecular inventory is suggestive, not definitive.",
        "wrap": "It is part of a broader push toward chemistry-resolved biogeochemistry. We have spent decades at the level of ‘DOC’ as a single tracer. Resolving the molecular composition is going to change how we model surface-ocean carbon dynamics.",
    },
    "ocean-c-p-decoupled": {
        "method": "They assemble data on dissolved organic carbon and dissolved organic phosphorus across the global ocean, fit transit-time models to the distributions, and infer separate residence times for the two elements.",
        "implication": "The headline is that ocean C and P have distinct residence times, despite often being assumed to cycle in lock step. Phosphorus turns over faster than carbon for the bulk of the dissolved organic pool. That decoupling complicates nutrient-based proxies for past carbon-pump strength, because the proxy implicitly assumes you can reconstruct C from P or P from C.",
        "caveat": "Estimating residence times from distributions requires assumptions about steady state and mixing that aren't perfectly met everywhere. So the absolute numbers are model-dependent, but the qualitative point — that C and P are not locked together — is robust.",
        "wrap": "It is a paper that paleo modellers and sediment-geochemistry folks will need to absorb. Lots of carbon-pump reconstructions implicitly assume C-P coupling. This says: stop doing that, or at least be explicit about the assumption.",
    },
    "reforestation-temperature-outcomes": {
        "method": "They run a suite of Earth-system-model reforestation experiments at varying spatial extents and locations, decomposing the temperature response into the carbon-uptake cooling effect and the biogeophysical effects — albedo, evapotranspiration, surface roughness.",
        "implication": "Reforestation cools globally between zero point one three and zero point two five degrees Celsius across their scenarios. But where you put the trees matters more than the total area: a comparable cooling can be achieved with about four hundred and fifty million hectares less area if you place reforestation strategically. Tropical reforestation cools strongly. Higher-latitude reforestation can warm via albedo loss, sometimes enough to offset the carbon gain.",
        "caveat": "The political reality is that the most effective places to reforest from a climate-cooling perspective are not the easiest places to actually reforest. Land tenure, food security, biodiversity trade-offs all push back against the temperature-optimal map. So this is an upper bound on what reforestation can do, not a policy roadmap.",
        "wrap": "But the message that geography beats area is genuinely useful. If you have a fixed reforestation budget, place it tropically and it does much more for the temperature target.",
    },
    "npp-soc-uncertainty-land-use": {
        "method": "An attribution study across global model simulations of soil organic carbon under different land-use change scenarios. They decompose the model spread into contributions from different processes: input fluxes — net primary productivity — versus turnover rates and stabilisation mechanisms.",
        "implication": "And net primary productivity is the dominant driver of inter-model uncertainty. That is, where models disagree about future SOC under land-use change, they are mostly disagreeing about how much carbon goes in, not how fast it leaves. Inputs, not turnover, are doing most of the disagreement.",
        "caveat": "That is partly because turnover parametrisations have been the focus of intense work for years and have somewhat converged. NPP under future climate is genuinely less constrained, especially under elevated CO₂ where models disagree strongly about fertilisation responses.",
        "wrap": "The actionable message is that if you want better SOC projections, work on better NPP first. Simple message, hard to actually deliver, because better NPP requires better photosynthesis, better water use, better stomatal models. But the diagnosis is clear.",
    },
    "old-river-carbon-routing": {
        "method": "They compile radiocarbon measurements on river-emitted CO₂ across hundreds of sites globally, then scale up to estimate the proportion of river CO₂ outgassing that is sourced from old, pre-aged carbon — millennial or older — versus contemporary photosynthate.",
        "implication": "And the answer is that fifty-nine plus or minus seventeen percent of global river CO₂ emissions come from old carbon. Translated to a flux that is roughly one point two plus or minus zero point three petagrams of carbon per year. That is similar in magnitude to terrestrial net ecosystem exchange. In other words, when rivers vent CO₂ they are venting a large slug of legacy carbon that the land took up long ago.",
        "caveat": "So the immediate question is: where is that old carbon coming from. Is it eroded soil organic matter, deep-aquifer carbon, fossil-rock weathering, or some combination? They make educated guesses but the source partitioning is an open problem.",
        "wrap": "It pairs nicely with the gas-transfer-velocity revision. One paper says rivers emit less than we thought; the other says a much larger fraction of what they do emit is old. Together they are reframing rivers from boundary nuisance to first-class carbon-cycle actor.",
    },
    "microplastics-radiative-forcing": {
        "method": "They combine measured optical properties of atmospheric microplastic and nanoplastic particles with a radiative-transfer model and global atmospheric distributions, isolating colour, size, composition, and aging as independent variables.",
        "implication": "And the headline number is a mean direct radiative forcing of about zero point zero three nine watts per square metre, with uncertainty around zero point zero one nine. That is roughly sixteen percent of black-carbon radiative forcing globally — a non-trivial slice. Regional peaks over the North Pacific Subtropical Gyre actually exceed black-carbon forcing by nearly fivefold. Colour drives most of it: black, yellow and red plastics absorb strongly; white particles are nearly transparent.",
        "caveat": "The optical properties are derived from a finite set of laboratory aging experiments, so the global aggregation involves big extrapolations. But the order of magnitude is meaningful and overlaps with what other groups are finding.",
        "wrap": "It puts microplastics into the short-lived climate forcer conversation alongside black carbon. Whether that translates into policy traction depends on how regulatory bodies absorb it.",
    },
    "greenland-subglacial-methane": {
        "method": "Stable-isotope analysis and radiocarbon dating along a two-thousand-kilometre transect of the western Greenland Ice Sheet margin. They sample subglacial meltwater as it emerges and trace the methane back to its source.",
        "implication": "And the methane is biogenic, produced by anaerobic microbes in subglacial sediments, with radiocarbon ages between fifteen hundred and forty-five hundred years. The implication is that the ice sheet was smaller during the mid-Holocene than its present margins, and boreal and tundra vegetation grew where ice now sits. The microbes have been quietly metabolising that buried organic matter ever since.",
        "caveat": "It does not say anything direct about how much methane will come out under future warming — the present flux is small. But it does say the ice sheet is more dynamically sensitive than the standard reconstructions imply.",
        "wrap": "And it joins a growing literature linking subglacial environments to greenhouse-gas fluxes. As the ice sheet retreats further, those legacy methane stores become potentially mobile, even if the magnitude is still uncertain.",
    },
    "soc-fertilisation-divergent-pathways": {
        "method": "A long-term, in this case a hundred-and-eighty-year, fertilisation experiment comparing organic and inorganic fertiliser regimes, with carbon partitioned between particulate and mineral-associated pools and microbial communities resolved by metagenomics.",
        "implication": "And the finding is that the two regimes converge on similar bulk SOC but get there via very different pathways. Organic fertilisation boosts microbial biomass and pushes carbon into both particulate and mineral-associated pools through bacterial residue formation. Inorganic fertilisation creates a carbon-limited environment, selects for oligotrophic microbes, and channels macromolecular carbon into mineral-associated form via enzyme-driven breakdown. Same total carbon, different stability profiles.",
        "caveat": "Same total carbon today is not the same total carbon under perturbation. The two pathways will respond differently to warming, drought, and tillage, and we do not yet have a good handle on which is more robust.",
        "wrap": "It also bears on the SOC-fertiliser policy conversation. If organic fertilisation produces more particulate carbon, it is more vulnerable to disturbance. The conventional ‘organic equals stable’ assumption is too simple.",
    },
    "redd-plus-causal-impact": {
        "method": "Causal-inference re-analyses of REDD+ avoided-deforestation projects, using matched control areas and a stress test for unobserved confounders to assess whether issued credits actually correspond to real reductions.",
        "implication": "And the finding is uncomfortable. Issued credits substantially exceed what credible counterfactuals can justify, and the discrepancy can only rarely be explained by unobserved confounders. So selection bias in how control areas were chosen, plus modelling choices, are the main drivers of over-crediting.",
        "caveat": "It is not saying every project is bogus — there are real conservation gains in some places. But it is saying that as an aggregate market, REDD+ credits are not a one-to-one representation of avoided emissions.",
        "wrap": "It pairs with the Science offsets paper later in the show. Two papers in one week saying voluntary carbon markets need ex-post certification against real counterfactuals — that is a regulatory message.",
    },
    "transpiration-photosynthesis-temperature": {
        "method": "Global synthesis of eddy-covariance flux observations, partitioning the temperature response of GPP and of transpiration separately at hundreds of sites across biomes.",
        "implication": "And the finding is structurally important. The optimal temperature for transpiration is consistently higher than the optimal temperature for photosynthesis. As warming proceeds, ecosystems will sustain water loss above the temperatures at which carbon uptake has already started to decline. So the land carbon sink takes the hit before the land water balance does.",
        "caveat": "How much above is the open question — it varies by biome, by water availability, and by canopy structure. So the global mean masks substantial regional variability that matters for projection.",
        "wrap": "It is a useful reframe of the land carbon-water coupling story. The decoupling is not symmetric, and that asymmetry is what we should be projecting forward.",
    },
    "tropical-offsets-overcrediting": {
        "method": "Independent assessment of tropical forest carbon offset projects using satellite-derived deforestation rates and matched counterfactuals to quantify avoided deforestation against the plausible-counterfactual rate.",
        "implication": "And the finding is that there are real conservation gains — projects do reduce deforestation relative to comparable unprotected areas — but that the credits issued substantially exceed what those gains represent. Selection bias in control areas and modelling choices, not the underlying remote-sensing data, drive the over-crediting.",
        "caveat": "‘Partial gains’ is a real and important caveat. The blanket-skeptical reading of forest offsets — that they do nothing — is not what this paper says. It says they do something, but they are over-credited.",
        "wrap": "Together with the REDD+ paper from earlier, it is a one-two punch on the voluntary forest-carbon market. The question now is how regulators and registries respond.",
    },
}


def pick_mode(n: int) -> tuple[str, int]:
    """Return (mode label, target words per paper)."""
    if n <= 7:
        return "deep-plus", 700
    if n <= 15:
        return "deep", 600
    if n <= 25:
        return "brief", 500
    return "brief", 450


INTRO = textwrap.dedent("""\
    [A] Welcome to The Carbon Cycle Weekly. I'm your host. This is the episode for May seventh, twenty twenty-six, and we are covering carbon-cycle research published in the past week — that is, the seven days from April thirtieth through May sixth.
    [B] And I'm your co-host. We have a lot to get through this week. Twenty-four papers across Nature, Nature Communications, Nature Climate Change, Nature Geoscience, Nature Plants, Nature Ecology and Evolution, Science, Science Advances, AGU Advances, Geophysical Research Letters, Communications Earth and Environment, Global Change Biology, P-N-A-S, New Phytologist, Ecology Letters, and Biogeochemistry.
    [A] The themes this week split into four. One: ocean and atmosphere — how AMOC, the Antarctic Intermediate Water, and surface-ocean chemistry are quietly rewriting the global carbon-budget story. Two: land — how soils, drylands, the Amazon, and old trees are responding to drought, heat, and warming. Three: the foundational numbers — wildfire black carbon, river carbon dioxide outgassing, and now even atmospheric microplastics all got revised this week. And four: forest carbon offsets, where two independent papers in the same week call out persistent over-crediting in the voluntary market.
    [B] Take a deep breath. We will go paper by paper. For each one we will tell you the journal, the date, the title, and the authors, and we will dig into what they found, how they found it, and why it matters.
    [A] Show notes with a timecode for every study and a link straight to the source are in the description. Let's get into it.
    """).strip()

OUTRO = textwrap.dedent("""\
    [A] Alright. That was twenty-four papers. Let me try to pull four threads through the whole episode.
    [B] One: even small biotic agents — like ants in soil, like phytoplankton releasing small organic molecules at the ocean surface — matter for global carbon at scale. The biology is doing more of the work than our process models give it credit for, and we are slowly building the chemistry-resolved, organism-resolved picture that closes the gap.
    [A] Two: foundational global numbers got revised this week, in both directions. River carbon dioxide outgassing came down. Wildfire black carbon mass went up. Both in the same week. That is a healthy reminder that even ‘settled’ boundary fluxes deserve a second look, and the next Global Carbon Budget will reflect both moves.
    [B] And three: AMOC weakening, drought-heat in the Amazon, Antarctic Intermediate Water shifts, drought legacies on GPP, drought-cyclone interactions, old-tree NSC strategy, dryland radiocarbon ages, and old-carbon routing through rivers — all of them point at the same uncomfortable theme. Ocean and ecosystem carbon storage is more sensitive to circulation, to compound extremes, and to long-residence-time pools than our budgets currently assume.
    [A] And four: voluntary forest-carbon markets had a tough week, with two independent papers — one in Nature Ecology and Evolution, one in Science — both finding substantial and persistent over-crediting. If you sell carbon offsets without ex-post certification against credible counterfactuals, you are increasingly going to get pushed back on by the literature.
    [B] If you took one thing away from this week's literature, it would be this: the carbon cycle has more memory in it than we like to admit, and the climate is starting to draw on that memory.
    [B] Show notes with timecodes and direct links to every paper are in the description. If you found this useful, share it with one researcher who would.
    [A] Thanks for listening. We will see you next week.
    [B] Take care.
    """).strip()


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:60]


def write_paper_segment(idx: int, p: dict, opener: str) -> str:
    """Render one paper segment as a 6-turn dialogue."""
    other = "B" if opener == "A" else "A"
    summary = p["summary"].strip()
    journal = p["journal"]
    date = p["date"]
    authors = p["authors"]
    title = p["title"]
    extras = DIALOGUE.get(p["slug"], {})

    ordinals = [
        "Up first", "Next up", "Our third paper", "Paper four",
        "Number five", "Paper six", "On to paper seven",
        "Paper eight", "Number nine", "Paper ten",
        "Number eleven", "Paper twelve", "Number thirteen",
        "Paper fourteen", "Number fifteen", "Paper sixteen",
        "Number seventeen", "And paper eighteen, the final one of the episode",
    ]
    ordinal = ordinals[idx] if idx < len(ordinals) else f"Paper {idx + 1}"

    intro_line = (
        f"{ordinal}, in {journal}, published on {date}. "
        f"Title: {title}. Authors: {authors}."
    )

    method = extras.get("method", "Let me describe the approach. " + summary)
    implication = extras.get("implication", "And the implication is significant.")
    caveat = extras.get("caveat", "There are caveats worth flagging.")
    wrap = extras.get("wrap", "It is a useful contribution to the literature.")
    broader = BROADER.get(p["slug"], "")

    # Per-paper handoff prompt before the closing thought, so each paper ends
    # with a real exchange rather than a single voice trailing off.
    handoff_prompts = [
        "And how does this fit with the broader literature?",
        "What else should the listener know to put this in context?",
        "Where does this leave the field?",
        "What is the next question this opens up?",
        "How should we read this against earlier work?",
        "And what do you think happens next on this question?",
        "What is the open thread you are watching?",
        "Where does this push the community next?",
    ]
    handoff = handoff_prompts[idx % len(handoff_prompts)]

    # 9-turn structure: intro, ask, summary, method, implication, caveat,
    # wrap, handoff prompt, broader-context answer.
    turns = [
        (opener, intro_line),
        (other, "What did they find?"),
        (opener, summary),
        (other, method),
        (opener, implication),
        (other, caveat),
        (opener, wrap),
        (other, handoff),
        (opener, broader if broader else "Honestly, I think the headline travels — this kind of result will be folded into next year's syntheses pretty quickly, and it should be."),
    ]
    return "\n".join(f"[{spk}] {txt}" for spk, txt in turns)


def main() -> None:
    papers = json.loads(PAPERS.read_text())
    n = len(papers)
    mode, words_per_paper = pick_mode(n)

    out: list[str] = []
    out.append("# The Carbon Cycle Weekly — Episode for May 7, 2026")
    out.append("")
    out.append(
        f"Dual-host alternating script. Papers found: {n}. Mode: {mode} "
        f"(target ~{words_per_paper} words per paper segment)."
    )
    out.append("")
    out.append(
        "Speaker tags `[A]` and `[B]` are parsed by `build_audio.py`. "
        "Host A is rendered with the female voice (Piper en_US-lessac-medium) "
        "and Host B with the male voice (Piper en_US-ryan-medium)."
    )
    out.append("")
    out.append("---")
    out.append("")

    out.append("[SEGMENT: intro]")
    out.append(INTRO)
    out.append("")

    for i, p in enumerate(papers):
        opener = "A" if i % 2 == 0 else "B"
        seg_name = f"paper-{i+1:02d}-{slugify(p['slug'])}"
        out.append(f"[SEGMENT: {seg_name}]")
        out.append(write_paper_segment(i, p, opener))
        out.append("")

    out.append("[SEGMENT: outro]")
    out.append(OUTRO)
    out.append("")

    OUT.write_text("\n".join(out))

    text = OUT.read_text()
    spoken_lines = [
        line for line in text.splitlines()
        if line.startswith("[A]") or line.startswith("[B]")
    ]
    spoken_words = sum(
        len(line.partition("] ")[2].split()) for line in spoken_lines
    )
    print(f"wrote {OUT}")
    print(f"  papers      : {n}")
    print(f"  mode        : {mode} (~{words_per_paper} w/paper)")
    print(f"  spoken lines: {len(spoken_lines)}")
    print(f"  spoken words: {spoken_words}")
    print(f"  est runtime : ~{spoken_words / 145:.1f} min @145wpm (Piper medium)")


if __name__ == "__main__":
    main()
