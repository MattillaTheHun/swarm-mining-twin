# Sources

Every number in the realistic preset is cited where it's used, in [scale_sheet.md](scale_sheet.md), and flagged there as **Measured** (field, lab or handbook data), **Vendor** (a manufacturer's claim) or **Estimate** (our own extrapolation). This page collects the same sources in one place, grouped by topic, with a line on what each one supports. The longer research notes behind them, with quotes and how each number was checked, are kept outside the repository.

The model is still illustrative: these sources anchor its scale and behaviour, not a fitted prediction for any real mine.

## Robot scale, travel, payload and charging (realism step 1)
- [Aramine L140B spec sheet](https://aramine.com/wp-content/uploads/2024/10/ARAMINE_L140B_102024_SPEC_EN.pdf): the smallest real underground loader class (1.1 m wide, ~1 t payload, 100 m duty cycle, ~5 km/h).
- [Sandvik LH201](https://geotechpedia.com/Equipment/Show/603/LH-201-Underground-Loader-): a second small-loader anchor for payload vs empty mass.
- [ANYbotics ANYmal X](https://www.anybotics.com/anymal-x-technical-specifications.pdf) and [ANYmal](https://www.anybotics.com/anymal-technical-specifications.pdf): travel speed and battery energy density of a robot this size.
- [Freire et al. 2023, Energies](https://mdpi.com/1996-1073/16/11/4399): the traction-energy floor per tonne-metre.
- [Sandvik LH518iB spec sheet](https://www.mining.sandvik/siteassets/product-documents/loaders/battery-electric-loaders/lh518ib-specification-sheet-english.pdf): mining battery packs, charge rates (0.5–1C) and charge times.

## Rock strength and breaking (step 2)
- [Rostami, rate = power × efficiency ÷ specific energy](https://dergipark.org.tr/en/download/article-file/408849): the rule used for dig rate.
- [Aydin et al. 2025](https://cris.unibo.it/bitstream/11585/1030892/1/2025_Aydin_Tinti_Boldini.pdf): specific energy of hard-rock TBMs.
- [Zhang & Ouchterlony, Rock Mech. Rock Eng.](https://link.springer.com/article/10.1007/s00603-021-02687-6): specific energy of percussive breaking.
- [BHM 2024, ROBOMINERS](https://link.springer.com/article/10.1007/s00501-024-01445-9): what a 30 kW research mining robot actually broke.
- [Ozyurt 2025, Applied Sciences](https://www.mdpi.com/2076-3417/15/20/11257): hydraulic hammers work well only below ~100 MPa.
- [WMC proceedings, Fen carbonatite](https://iimp.org.pe/WMC/actas/Track-6-Mining-Engineering-and-Mine-Planning/44/): rock mechanics of a real REE deposit (weak zones from alteration).

## Power and roles (step 3)
- [International Mining 2023, narrow-vein low-profile mining](https://aramine.com/wp-content/uploads/2023/07/NARROW-VEIN-LOW-PROFILE-MINING2.pdf): battery tramming plus plug-in drilling (Resemin Troidon).
- [International Mining, Sandvik LH514BE](https://im-mining.com/?p=80653): cable reel plus battery for relocation.
- [Sandvik LH514iE spec sheet](https://www.mining.sandvik/siteassets/product-documents/loaders/electric-loaders/lh514ie-specification-sheet-pdf.pdf): tether reel length.
- [Paraszczak et al. 2014](https://repqj.com/index.php/repqj/article/view/2302): one tethered machine per working area in practice.
- [BatteryDesign.net cell roadmap](https://www.batterydesign.net/cell-energy-density-roadmap-2035/) and [IEA Global EV Outlook 2025](https://www.iea.org/reports/global-ev-outlook-2025/electric-vehicle-batteries): the "battery 2030" projection.
- [Cao et al. 2023](https://arxiv.org/abs/2305.00271): multi-tether robot coordination shown with only three machines.

## Ground control and backfill (step 4)
- [Hall 1987, Mining of narrow steeply dipping veins](https://www.curlymike.com.au/wp-content/uploads/2021/10/Mining-of-Narrow-Steeply-Dipping-Veins.pdf): drift-and-fill at Cluff Lake, openings capped at 2.5 m.
- [MDPI 2025, Applied Sciences](https://www.mdpi.com/2076-3417/15/8/4487): the primary/secondary drift-and-fill sequence.
- [Brady, Martin & Pakalnis (NIOSH)](https://stacks.cdc.gov/view/cdc/8692/cdc_8692_DS1.pdf): span measured as the largest circle in the roof; spans that stood or caved by rock quality.
- [Lee & Gu, ACG](https://papers.acg.uwa.edu.au/d/1752_37_Lee/37_Lee.pdf): loose waste fill is never left as a free face.
- [Veenstra 2015, ACG](https://papers.acg.uwa.edu.au/d/1504_25_Veenstra/25_Veenstra.pdf) and [Grabinsky 2023, ACG](https://papers.acg.uwa.edu.au/d/2355_19_Grabinsky/19_Grabinsky.pdf): cure times for cemented fill.
- [Li & Aubertin 2014 (Mitchell et al. 1982)](https://publications.polymtl.ca/5004/1/2014_Li_Improved_method_assess_required_strength.pdf): required fill strength grows with exposed height.
- [Yowa 2020 thesis (JCU)](https://researchonline.jcu.edu.au/68913/1/JCU_68913_Yowa_2020_thesis.pdf) and [Sivakugan et al.](https://link.springer.com/content/pdf/10.1007/s40891-015-0020-8.pdf): binder content of paste fill.
- [Penn State MNG230](https://courses.ems.psu.edu/mng230/book/export/html/907) and [ACG 2026, paste article](https://acg.uwa.edu.au/2026/05/01/paste-article-by-teresa-bellver-baca-and-ignacio-aguilar-sanchez-sika/): fill as a share of mining cost; cement's share of the fill bill.
- [Int. J. Mining, Reclamation & Environment review 2021](https://www.tandfonline.com/doi/full/10.1080/17480930.2021.1949878): extraction benchmarks by mining method.

## Sensing and grade control (step 5)
- [RSC Analytical Methods Committee, portable XRF brief](https://www.rsc.org/images/portable-x-ray-fluorescence-analysis-technical-brief-41_tcm18-214830.pdf): XRF reads only the surface.
- [Ross et al. 2014](https://inrs.ca/wp-content/uploads/2020/09/ross-et-al-GEEA-pXRF1-2014-web.pdf): mineral patchiness dominates XRF error on unprepared rock.
- [Gallhofer & Lottermoser 2018](https://doaj.org/article/33b205e6db554ad08086119267d0d190): factory calibration can be more than 50% off.
- [USGS, REE potential from integrated geophysics](https://www.usgs.gov/publications/rare-earth-mineral-potential-southeastern-us-coastal-plain-integrated-geophysical): thorium gamma as a monazite (REE) proxy.
- [arXiv 1809.03413](https://arxiv.org/pdf/1809.03413): ~15 cm of rock gives 95% of a gamma signal.
- [USGS Minerals Yearbook, thorium](https://pubs.usgs.gov/myb/vol1/2019/myb1-2019-thorium.pdf): monazite carries ~10× the thorium of bastnäsite.
- [US Patent 9201029](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9201029): drill cuttings smear between depth intervals.
- Probe-hole length: [RMT jackleg spec](https://www.rminingtools.com/mining-tools/slim-drill/rmt-330-jld-jackleg-drill) (hand-held drills reach ~6 m with extension rods); [ESA, ExoMars deep drilling](https://www.esa.int/Science_Exploration/Human_and_Robotic_Exploration/Exploration/ExoMars/First_deep_drilling_success_for_ExoMars) (a rover drill that joins rods to reach 2 m on < 100 W); [Acker Diamond ACE](https://directindustry.com/prod/acker-drill-company/product-59011-1525725.html) (portable core rigs are 11–130 kW machines).
- Robotic narrow-vein mining by drilling: [International Mining on Novamera](https://im-mining.com/tag/sustainable-mining-by-drilling) (pilot holes map the vein, then are reamed out).
- [Minerals 2023, bucket XRF at Cadia](https://www.mdpi.com/2075-163X/13/5/672): bucket sensing against belt samples.
- [International Mining, KGHM](https://im-mining.com/?p=64692) and [Minerals 2019, sampling in underground grade control](https://www.mdpi.com/2075-163X/9/4/238): lab turnaround (36 h+, target ≤ 24 h).
- [Queen's University, grade-control misclassification](https://geomet.engineering.queensu.ca/wp-content/uploads/2022-05-Ntiri-Grade-Control.pdf) and [CIM Magazine, MineSense](https://www.cim.org/industry-partners/spotlights-2024/minesense/): how often real grade control sends rock the wrong way.
- Soft sensors and lab bias updates, the process-industry version of calibrating XRF with lab results: [process-analytics guidelines, arXiv 2211.06440](https://arxiv.org/pdf/2211.06440) (lab results arrive hours to days late; bias set from the latest accepted sample); [soft-sensor bias update patent](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11078428); [IFAC 2020, Kalman-filter adaptation of soft sensors](https://ifatwww.et.uni-magdeburg.de/ifac2020/media/pdfs/1992.pdf). Background only (read via search summaries); no parameter depends on them.

## Radio and beacons (step 6)
- [Zhou, Plass, Jacksha & Waynert 2015, RF propagation in mines and tunnels (NIOSH)](https://stacks.cdc.gov/view/cdc/228212): tunnels act as lossy waveguides; measured loss per 100 m by frequency.
- [Emslie, Lagace & Strong 1973 (NIOSH Stacks)](https://stacks.cdc.gov/view/cdc/9343): the waveguide formula used to scale those losses down to 0.5 m drifts.
- [Jacksha & Zhou 2016, RF propagation around corners (NIOSH)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5472338/): 27–58 dB lost at one 90° corner at 2.4 GHz.
- [ITU-R P.2040-3](https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.2040-3-202308-I!!PDF-E.pdf) (tabulated by [MathWorks](https://www.mathworks.com/help/comm/ref/buildingmaterialpermittivity.html)): radio loss per metre through rock-like materials.
- [Bluetooth SIG, understanding range](https://www.bluetooth.com/learn-about-bluetooth/key-attributes/range/): the BLE link budget.
- [Tranzatto et al., CERBERUS at DARPA SubT](https://ar5iv.labs.arxiv.org/html/2201.07067) and [Team CERBERUS wins](https://arxiv.org/pdf/2207.04914): droppable breadcrumb radios, and what went wrong when they were dropped too far apart.
- [Hudson et al., CSIRO Data61 at SubT](https://arxiv.org/pdf/2104.09053): bandwidth halves per mesh hop.
- [Saboia et al., ACHORD (CoSTAR)](https://arxiv.org/pdf/2206.02245): autonomous drops to keep the link strong; measured reach in a limestone mine.
- [IEEE Spectrum, how SubT teams solved comms](https://spectrum.ieee.org/how-teams-are-solving-the-biggest-challenge-at-darpa-subt): "drop just before you lose contact".
- [CIM Magazine, the bandwidth backbone](https://magazine.cim.org/en/technology/the-bandwidth-backbone/): commercial mine mesh spacing and automation bandwidth.
- [Epiroc, picking tags for underground tracking](https://www.epiroc.com/en/digital-solutions/digital-transformation-zone/how-to-pick-tags-for-mining): BLE beacons as fixed tunnel reference points, 3–4 year batteries (vendor).

## Honest exploration (step 8)
Read via search summaries; each link is where the claim was found. The geology and pXRF error settings built on them are estimates.
- pXRF on REE: [a pXRF study on certified reference materials](https://katalog.lib.cas.cz/KNAV/EdsRecord/edsair,edsair.doi...........2959ecaf574a57c6d000fd15ae3cd4e8) found La, Ce, Nd, Pr and Y within 17% of certified values (RSD ≤ 3.7%) above 1,000 ppm. The [CAMIRO pXRF Phase II report](https://www.scribd.com/document/539154587/Camiro-Pxrf-Phase-2-Report) found accuracy inconsistent between instruments, even from one maker, and advises matrix-specific calibration.
- Chips vs prepared samples: [Thermo Scientific, grade control on RC chips](https://assets.thermofisher.com/TFS-Assets/CAD/Application-Notes/IronOreGradeControl-AppSummary-2012Aug22.pdf) (vendor): correlation with the lab was 0.89 on piled chips and 0.996 once crushed and pulverised.
- Sludge (probe-hole cuttings): [911Metallurgist forum](https://redesign.911metallurgist.com/geology/sludge-holes-and-mixing-with-chip-sampling) (anecdotal): "poor" for grade, and it smears a vein wider than it is.
- Narrow veins are erratic: [Dominy et al. 2018, Minerals 8(6):232](https://www.mdpi.com/2075-163X/8/6/232) (high in-situ nugget effect); [Dominy et al., SAIMM 2010](https://scielo.org.za/pdf/jsaimm/v110n6/03.pdf) (narrow, < 3 m systems need strong geological control); Dominy's grade-control mapping work (via [ResearchGate 289849942](https://www.researchgate.net/publication/289849942)): vein systems hold barren and productive segments. A claim that narrow veins are often discontinuous at drill spacing (attributed to Dominy 2003) could not be confirmed.
- Bokan Mountain, Alaska: [USGS, Dotson zone geochemistry and mineralogy](https://www.usgs.gov/publications/geochemistry-and-mineralogy-dotson-zone-hree-deposit-bokan-mountain-peralkaline): a 2.5 km by 50 m zone of thin dikes, each "rarely more than 2 m wide".
- Not found: typical surface-drill spacing for narrow REE veins. Fault sizes now have a source (step 10); the number of faults per slice is still an estimate.

## Real mines as a yardstick (step 10)
- [Lucky Friday technical report, SLR for Hecla, 2022](https://www.sec.gov/Archives/edgar/data/719413/000143774922004164/ex_338336.htm) (SEC Exhibit 96.2): mining widths, dilution, extraction, fill cure and strength, grade variograms, reconciliation, costs, development and workforce at a deep narrow-vein silver mine.
- [Idaho Strategic Resources 10-K for 2024](https://www.sec.gov/Archives/edgar/data/1030192/000165495425003575/idr_10k.htm): the Golden Chest gold mine, which uses underhand drift-and-fill; tonnage and costs per tonne.
- [Ucore, Bokan–Dotson Ridge resource update, April 2026](https://investornews.com/member_news/ucore-updates-mineral-resource-estimate-and-technical-report-for-bokan-dotson-ridge-rare-earth-property/?print=pdf): grade, tonnage, density, heavy rare-earth share and the 1.5 m mining width.
- [Narantsetseg 2014, University of Alaska Fairbanks](https://scholarworks.alaska.edu/uaf_grad_engineering/38) (abstract only): acid leaching of real Bokan ore.
- [Stopić & Friedrich 2019](https://doi.org/10.5937/vojtehg67-20103): leaching bastnäsite ore from Fen, Norway, with five reagents.
- [Lathrop et al. 2022, Frontiers in Earth Science](https://www.frontiersin.org/articles/10.3389/feart.2022.907543/full): how far faults move for their length, from 4,059 faults. Its abstract and results print different coefficients; see the reading note in step 10.
- [Fajber & Simandl 2012, BC Geological Survey](https://cmscontent.nrs.gov.bc.ca/geoscience/publicationcatalogue/Paper/BCGS_P2012-01-14_Fajber.pdf): portable XRF against the lab for rare earths in phosphate rock, before and after calibration.
- [Dominy et al. 2018, Minerals 8(5):186](https://www.mdpi.com/2075-163X/8/5/186): nugget effect, drill spacing and reconciliation at a narrow gold vein.
- [Hou et al. 2023, Sustainability](https://www.mdpi.com/2071-1050/15/1/216): simulated truck–loader matching at an underground gold mine.

## Plant and supply chain (backlog ideas, not in the model yet)
- [Dong et al. 2021, ACS Central Science](https://par.nsf.gov/servlets/purl/10356925) (free copy, NSF repository): a column of the protein lanmodulin that captures and separates rare earths; the pH limits, capacity and reuse figures in the backlog.
- [Bioleaching of rare earth elements, review, Minerals 2023](https://www.mdpi.com/2075-163X/13/9/1186): recovery by mineral and microbe; why biology suits waste better than vein ore.
- C&EN news stories, used for context only, not for model numbers: [Pentagon loans for rare-earth processing](https://doi.org/10.47287/cen.511094.newsarticle) (June 2026), [biotechnology in mining](https://doi.org/10.47287/cen.648862.newsarticle) (October 2026), [Alta Resource Technologies](https://doi.org/10.47287/cen.570649.featurearticle) (October 2026).

## Designed experiments and Bayesian optimisation (how_it_works §6)

- Rummukainen et al. (2024), *Heliyon*, "Traditional or adaptive design of experiments? A pilot-scale comparison on wood delignification", [doi](https://doi.org/10.1016/j.heliyon.2024.e24484). Three factors: a 15-run Box-Behnken design against 5 + 10 Bayesian runs. Similar optimum, no fewer experiments with BO, and the DOE's model was the better one away from the optimum.

## Localisation and navigation (explainer, how_it_works §9)
- [Sandvik AutoMine](https://magazine.cim.org/en/technology/a-heavy-machine-with-a-light-touch) (CIM Magazine) and [AutoMine mapping solutions brochure](https://www.mining.sandvik/siteassets/product-documents/automation/automine-mapping-solutions-product-brochure_2026.1.pdf): autonomous loaders navigate underground without GPS using lasers, sensors and gyroscopes; lidar builds the 3D mine map.
- [Ebadi et al. 2022, Present and future of SLAM in extreme underground environments](https://arxiv.org/pdf/2208.01787): the best underground lidar SLAM drifts about 0.1–0.5% of distance travelled; loop closure keeps error bounded; repetitive tunnels can distort maps.
- [LAMP (CoSTAR), arXiv 2003.01744](https://arxiv.org/pdf/2003.01744) and [CTU-CRAS-NORLAB at SubT, arXiv 2110.05911](https://arxiv.org/pdf/2110.05911): multi-robot mapping in mines; vertical drift and loop-closure outliers.
- [Application of UWB sensors in mining, Sensors 2023](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9823746/) and [TOA ranging in tunnels, arXiv 1312.6415](https://ar5iv.labs.arxiv.org/html/1312.6415): UWB ranging is accurate in line of sight and biased without it (search summaries).
- Drift from wheels and gyros (step 11): [Wheel-INS, arXiv 1912.07805](https://arxiv.org/abs/1912.07805) measured 0.6–2.3% of distance travelled for wheel-plus-inertial systems on a ground vehicle, over six tests. [Helmick et al., Slip compensation for a Mars rover](https://robotics.jpl.nasa.gov/media/documents/iros_final_submitted.pdf) (JPL) puts wheel odometry alone at 10% or worse in rough, slippery terrain. The step 11 defaults (3%, and 10% as the hard case) are our choice within that range. No measured figure for a small tracked robot in a mine was found.
- UWB ranging error (step 11): [Flueratoru et al., arXiv 2104.11042](https://arxiv.org/abs/2104.11042) compares devices in clear and blocked conditions; thick walls and people add tens of centimetres. The 0.15 m used for clear line of sight is an estimate.
- Lidar in tunnels (step 11): [Zhang, Kaess & Singh, ICRA 2016](https://www.cs.cmu.edu/~kaess/pub/Zhang16icra.html) on degeneracy, the directions a scan can't pin down (abstract read). [Zhen & Scherer, CMU](https://www.ri.cmu.edu/app/uploads/2019/06/root.pdf) found lidar and UWB ranging complementary in a tunnel; [CM-LIUW-Odometry, arXiv 2511.01379](https://arxiv.org/abs/2511.01379) fuses lidar, inertial, UWB and wheels in a coal mine (search summaries of both). The model's 10 m reach, 0.10 m wall match and 0.05 m map accuracy are our estimates.
- [Livox Mid-360 specifications](https://www.livoxtech.com/mid-360/specs): a 265 g, 6.5 W 3D lidar (vendor).
- [Wittlinger, Wehner & Wolf, the desert ant odometer](https://pubmed.ncbi.nlm.nih.gov/17210957/) and [Springer 2024, path integration and views](https://link.springer.com/article/10.1007/s00359-024-01725-2): ants navigate by path integration (counting strides plus a compass) and add learned landmarks.

## Traffic and division of labour (explainer, how_it_works §14)
- [Aguilar et al. 2018, *Science*](https://doi.org/10.1126/science.aan3891): fire ants digging in narrow tunnels, and digging robots copying them. Sharing the work unequally and turning back from a crowd kept the tunnels from clogging (abstract read, via PubMed). Our two rules in step 18 are simplified versions of these ideas, not the paper's model.
