# Automated Avalanche Terrain Exposure Scale (ATES) mapping – local validation and optimization in western Canada

Sykes et al. (2024), Natural Hazards and Earth System Sciences. doi:10.5194/nhess-24-947-2024

Source: publisher. Licence: https://creativecommons.org/licenses/by/4.0/

Text extracted from the PDF by pdftotext: tables, equations and figure text may be garbled. Check numbers against the original before relying on them.

© Author(s) 2024. This work is distributed under the Creative Commons Attribution 4.0 License.

Automated Avalanche Terrain Exposure Scale (ATES) mapping – local validation and optimization in western Canada John Sykes1,2 , Håvard Toft3,4 , Pascal Haegeli5 , and Grant Statham5,6 1 Geography Department, Simon Fraser University, Burnaby, British Columbia, Canada 2 Chugach National Forest Avalanche Center, Girdwood, AK, USA 3 Norwegian Water Resources and Energy Directorate, Oslo, Norway 4 Center for Avalanche Research and Education, UiT the Arctic University of Norway, Tromsø, Norway 5 School for Resource and Environmental Management, Simon Fraser University, Burnaby, British Columbia, Canada 6 Parks Canada, Banff, Alberta, Canada

Correspondence: John Sykes (john_sykes@sfu.ca) Received: 12 July 2023 – Discussion started: 22 September 2023 Revised: 9 January 2024 – Accepted: 9 January 2024 – Published: 20 March 2024

Abstract. The Avalanche Terrain Exposure Scale (ATES) is a system for classifying mountainous terrain based on the degree of exposure to avalanche hazard. The intent of ATES is to improve backcountry recreationist’s ability to make informed risk management decisions by simplifying their terrain analysis. Access to ATES has been largely limited to manually generated maps in high-use areas due to the cost and time to generate ATES maps. Automated ATES (AutoATES) is a chain of geospatial models which provides a path towards developing ATES maps on large spatial scales for relatively minimal cost compared to manual maps. This research validates and localizes AutoATES using two ATES benchmark maps which are based on independent ATES maps from three field experts. We compare the performance of AutoATES in two study areas with unique snow climate and terrain characteristics: Connaught Creek in Glacier National Park, British Columbia, Canada, and Bow Summit in Banff National Park, Alberta, Canada. Our results show that AutoATES aligns with the ATES benchmark maps in 74.5 % of the Connaught Creek study area and 84.4 % of the Bow Summit study area. This is comparable to independently developed manual ATES maps which on average align with the ATES benchmark maps in 76.1 % of Connaught Creek and 84.8 % of Bow Summit. We also compare a variety of DEM types (lidar, stereo photogrammetry, Canadian National Topographic Database) and resolutions (5–26 m) in Connaught Creek to investigate how input data type affects AutoATES performance. Overall, we find that DEM resolution and type

are not strong indicators of accuracy for AutoATES, with a map accuracy of 74.5 % ± 1 % for all DEMs. This research demonstrates the efficacy of AutoATES compared to expert manual ATES mapping methods and provides a platform for large-scale development of ATES maps to assist backcountry recreationists in making more informed avalanche risk management decisions.

## Introduction

Snow avalanches are a complex and dynamic natural hazard in cold mountainous regions worldwide. In North America and Europe, on average approximately 140 people are killed by avalanches each year (Avalanche Canada, 2022; Colorado Avalanche Information Center, 2020; Techel et al., 2016), with most of those fatalities being individuals recreating in mountainous terrain such as backcountry skiers or snowboarders, snowmobilers, mountaineers, and hikers. In most avalanche accidents and fatalities, the victim(s) is a member of the group that triggered the avalanche (Schweizer and Lütschg, 2001; Jamieson et al., 2010). Avalanche forecast centers exist in many economically developed countries to provide avalanche risk management information to the public in the interest of decreasing the rate of avalanche accidents. Forecast centers typically provide daily reports describing the avalanche danger level as well as detailed descriptions of specific types of avalanche problems

Published by Copernicus Publications on behalf of the European Geosciences Union.

that could be triggered (Statham et al., 2018, 2010). However, forecast products generally do not provide information on specific locations that are safe for the current conditions. That decision is left to the end user, who can control their risk exposure by choosing terrain that is more or less likely to produce an avalanche under the current conditions. In 2006, the Avalanche Terrain Exposure Scale (ATES) was developed by Parks Canada to provide a systematic approach to classifying avalanche terrain and assist backcountry recreationists in making appropriate and informed risk management decisions. ATES is broken into two models: the communication model and the technical model. The communication model provides accessible and simple descriptions of the ATES classes for a general audience. Each ATES class is defined based on the slope angle, common terrain characteristics, and level of avalanche exposure. The technical model is oriented towards avalanche professionals or avalanche education audiences who are interested in detailed analysis of avalanche terrain based on an extensive list of terrain characteristics. The original ATES uses 11 terrain characteristics to classify avalanche terrain into a three-level scale (Statham et al., 2006). An updated version, ATESv2, uses a simplified list of eight terrain characteristics to classify avalanche terrain into an expanded five-level scale (Table 1) (Statham and Campbell, 2023). In practice, the ATES system has been used to classify linear routes based on the highest level of avalanche terrain exposure along a given route and as zonal polygons where an entire drainage or mountain region is broken into polygons with similar terrain characteristics and assigned an ATES rating (Statham et al., 2006; Campbell and Marshall, 2010). Each of these use cases is relevant for different applications depending on the local terrain and the usage patterns of backcountry recreationists. For example, snowmobile trails, cross-country ski trails, or ice climbing routes that travel through avalanche terrain but remain on a known and established route are well suited to a linear ATES rating. However, activities like backcountry skiing or mountain snowmobile riding often involve travel on less defined routes within a drainage or valley which is better suited to zonal ATES mapping. Examples of both linear and zonal ATES ratings can be found across Canada (Avalanche Canada, 2023; Parks Canada, 2023), in guidebooks for selected locations in Canada and the United States, as well as in selected locations in Europe like the Aran Valley in the Pyrenees, Jura Mountains in Switzerland, and in Norway (Gavaldà et al., 2013; Pielmeier et al., 2014; Larsen et al., 2020). One challenge of creating ATES maps is the amount of time and cost required for human experts to determine ATES ratings. Efforts to develop a desktop-based ATES mapping workflow have helped to decrease the time and cost by using geospatial tools to create preliminary maps which are then refined by local experts (Campbell and Gould, 2013). However, this process largely relies on manual interpretation of geospatial data to determine ATES ratings, so costs are still

too high to create ATES ratings for large swaths of mountainous terrain. Hence, the development of ATES maps has so far been limited to high-traffic areas where the costs are justified relative to the large number of backcountry users. However, a fully automated approach is required to sufficiently reduce the cost and time necessary to apply ATES on a larger scale and make terrain ratings feasible for more areas. Automated ATES (AutoATES v1.0) was originally developed by Larsen et al. (2020) using Geographic Information System (GIS) modeling to classify terrain into ATES ratings based on terrain characteristics including slope angle, location of avalanche release areas, and avalanche runout distance. This research showed the ability of AutoATES v1.0 to capture the critical terrain features that are incorporated in manual ATES ratings and highlighted some differences in the scale and resolution of human versus automated maps. The ability to process AutoATES v1.0 for the entire mountainous area of Norway (365 246 km2 ) demonstrated vastly improved cost effectiveness for large-scale mapping compared to manual methods, which warrants continued development and validation of the model. To utilize its full potential, AutoATES needs to be able to generate ATES ratings for any mountainous region worldwide using locally available input datasets. Some key challenges are evaluating the impact of different snow climates (Mock and Birkeland, 2000) and determining how different types of DEM and forest input data affect the output of AutoATES (Bühler et al., 2011). Regional differences in snow climate impact typical avalanche types (Haegeli and McClung, 2007) and how snow cover alters the shape of the landscape (Veitinger et al., 2014), which have implications for identifying avalanche release areas and simulating avalanche runout. High-quality validation data are critical for testing AutoATES in different snow climates and with different input datasets. Despite fundamental differences in how automated versus manual methods generate ATES ratings, manual maps created by local experts are the best available dataset for AutoATES validation. Further, the potential to localize AutoATES maps based on expert-derived manual maps by fine tuning input parameters for specific regions can improve their performance beyond what is possible using theoretically derived input parameters. This article presents an approach for localizing and validating AutoATES based on comparison with manual ATES maps and tests the impact of different types of DEM data on the performance of AutoATES, which is part of a broader effort to update standards for ATES mapping. While detailed information on the development of the ATESv2 classification system can be found in Statham and Campbell (2023), we use a grid search method (Bühler et al., 2018) to optimize the AutoATES input parameters for our study areas using manual ATES maps to assess accuracy. Our study areas are located in mountain ranges with distinct snow and avalanche climates, enabling comparison of optimal input parameters for different regions.

Table 1. ATESv2 technical model from Statham and Campbell (2023). Criteria highlighted in bold indicate default values that automatically place the ATES rating into that category or higher.

## Methods

## 2.1 Study areas and input data

To validate and optimize the AutoATES model, we selected two test sites in mountain ranges with distinct avalanche and topographic characteristics in western Canada (Figs. 1 and 2). Utilizing multiple test sites provides the opportunity to compare the optimal input parameters for different areas. The availability of input data varies by region, which is a critical consideration when applying the AutoATES model. 2.1.1 Connaught Creek, Glacier National Park, British

Columbia

Connaught Creek (Fig. 1) is located at the summit of Rogers Pass in the Selkirk Mountains, British Columbia, within the boundaries of Glacier National Park. Elevations in the study area range from approximately 1300 to 2700 m with generally steep rocky terrain at higher elevations and densely forested terrain at lower elevations. Connaught Creek is exposed to overhead avalanche hazard from both sides of the valley, which makes assessing avalanche terrain exposure challenging. The area is characterized by a transitional snow climate with strong maritime influence (Hägeli and McClung, 2003).

The seasonal avalanche character depends on the strength of the maritime influence. The most important types of persistent weak layers are facet–crust combinations, which typically form after early season rain-on-snow events, and surface hoar. Rogers Pass has a long-standing avalanche control program due to the presence of the Trans-Canada Highway and the Canadian Pacific Railroad. Several high-resolution DEM datasets have been generated for this area, which makes it an ideal location to evaluate the impact of DEM resolution and type on the performance of the AutoATES model. Available DEM data include a 1 m lidar digital terrain model (DTM) based on data collected in 2015, 10 m satellite stereo photogrammetry digital surface model (DSM) based on data collected in 2015 and 2016, 17 m Canadian National DSM (CDEM), and 26 m Advanced Land Observation Satellite (ALOS) global DSM. For forest data we used the British Columbia Vegetation Resource Inventory (BC VRI), which provides polygonbased forest characteristic information across all of British Columbia, Canada (Sandvoss et al., 2005). The dataset is generated using a combination of aerial photograph interpretation and local study plots to interpolate a wide range of forest characteristics, including relevant characteristics for capturing avalanche forest interaction such as crown cover,

Figure 1. Connaught Creek study area. Inset map shows location of Glacier National Park. (a) Greater area of Glacier National Park, British Columbia, Canada. (b) Connaught Creek in a 3D view and overview photo.

stem density, and basal area (Bebi et al., 2009; Viglietti et al., 2010). We extracted the forest characteristics crown cover, stem density, and basal area from the BC VRI dataset and converted them to raster layers with the same resolution and alignment as the input DEM. We also used the British Columbia Land Cover Classification Scheme to create a binary raster of forest extent based on the BC VRI dataset (Ministry of Sustainable Resource Management, 2002). 2.1.2 Bow Summit, Banff National Park, Alberta

Bow Summit (Fig. 2) is a popular backcountry recreation site located in Banff National Park in the Rocky Mountains of Alberta, Canada. Elevations range from approximately 1900 to 2800 m, with a steep alpine ridge running along the western study area boundary which gradually transitions into lower-angle forested terrain at lower elevations with several large avalanche paths descending into treeline. Compared to Connaught Creek, this study area does not have overlapping avalanche paths from opposite sides of the valley and therefore the overhead exposure is more well-defined. The snow climate in Bow Summit is continental, which is typical of the Canadian Rocky Mountains and generally characterized by cold temperatures, lower overall snow depth, and presence of persistent weak layers (Haegeli and McClung, 2007). Deep persistent slab avalanche problems are more prevalent in the Canadian Rockies than other mountain ranges in western Canada, with the most common weak

layer types being early-season faceted layers and depth hoar (Shandro and Haegeli, 2018). There is a notable lack of freely available high-resolution DEM data in Bow Summit, with the 26 m ALOS DSM being the best data that we could locate. While the ALOS DSM is not the optimal input dataset for capturing high-precision terrain characteristics, it has the benefit of being freely available worldwide and having relatively high accuracy compared to other low-resolution global DEMs (Kramm and Hoffmeister, 2019). For forest data we use the Banff National Park vegetation resource inventory (Parks VRI), which was generated based on the methods of the BC VRI dataset. We extracted the same forest variables from the Parks VRI (forest extent, crown cover, stem density, basal area) to characterize forested areas in Bow Summit.

## 2.2 AutoATES

The basic processing steps of the AutoATES model are (1) potential avalanche release area (PRA) modeling, (2) avalanche runout simulation, and (3) ATES classification (Fig. 3). This article is focused on optimization of step 3, the ATES classification, based on local validation data (Fig. 3, step 3). This section will provide a brief overview of the entire AutoATES model as applied in our study areas with a more detailed description of the ATES classification step. See

Figure 2. Bow Summit study area. Inset map shows location of Banff National Park. (a) The greater area of Banff National Park, Alberta, Canada. (b) Bow Summit in a 3D view and overview photo of central portion of study area.

Toft et al. (2023) for a more detailed description of the processing methods and development of AutoATESv2.0 model.

## 2.2.1 Potential avalanche release area model

The PRA model is adapted from Veitinger et al. (2016) with updates to include forest density based on the prior research of Sharp et al. (2018). The output of the PRA model is a continuous raster with values ranging from 0 to 1 indicating the likelihood of each pixel being an avalanche release area. To utilize the PRA output to define the spatial extent of avalanche release areas in the runout simulation, we created a binary PRA raster using a cutoff threshold of 0.15. This PRA cutoff parameter can be tuned based on the desired avalanche frequency scenario and local forest character (Toft et al., 2023). We did not include the PRA threshold in our grid search to optimize the ATES classification because running the subsequent avalanche runout simulations repeatedly requires extensive computer processing time.

## 2.2.2 Avalanche runout simulation

Capturing overhead exposure and avalanche runout in the AutoATES model relies on the Flow-Py avalanche simulation software developed by D’amboise et al. (2022). Based on recommendations from the developers, input from Parks Canada avalanche experts, and local testing, we use the following input settings to run Flow-Py: maximum alpha angle 24°, exponent 8, flux threshold 0.003, and max zδ 270. To capture the interaction of forests and avalanche runout, we used the “forest_detrainment” branch of the Flow-Py GitHub repository. This version of Flow-Py includes functions to achttps://doi.org/10.5194/nhess-24-947-2024

count for forest friction and detrainment of snow in forested terrain (Neuhauser et al., 2020). To apply this version of Flow-Py the basal area raster was scaled to the range of 0 to 1 to represent forest density.

## 2.2.3 AutoATES classifier

The final step in the AutoATES modeling chain is to produce the ATES classification. Currently, AutoATES does not include non-avalanche terrain (class 0) due to the high level of certainty required for assigning this class and the associated implications for risk management decisions. AutoATES classification can be broken down into three distinct steps: (1) initial classification based on slope angle, alpha angle, and overhead exposure parameters; (2) updating the ATES classification based on forest density, forest extent, and PRA extent; and (3) removing small islands of cells. In the first step of the ATES classification, we produce three separate raster layers with ATES ratings solely based on the slope angle, alpha angle, and overhead exposure rasters. The ATES ratings of these layers are determined by the slope angle thresholds (SAT12, SAT23, SAT34), alpha angle thresholds (AAT12, AAT23), and overhead exposure thresholds (OE12, OE23) that separate the different classes. For each pixel, we take the maximum rating of these three rasters to determine the initial ATES rating (classes 1–4). Once the initial ATES classification is completed, we use the forest density and PRA extent rasters to update the ATES ratings. Using the initial ATES classification (1–4), forest density (10–40), and the binary PRA (no or yes), we create a reclassification scheme with unique values for each combination of ATES rating, forest density, and PRA value (Table 2).

Figure 3. Automated ATES processing and validation workflow.

Due to low spatial resolution of the BC VRI basal area forest dataset near the treeline, we used an additional forest dataset, based on the BC Land Cover Classification Scheme level-4 vegetation type (Ministry of Sustainable Resource Management, 2002), to create a binary forest extent layer in order to convert pixels that were initially classified as extreme (4) to complex (3). This helps improve the classification accuracy of extreme (4) terrain and aligns with the definition of extreme terrain as having “few or no trees” in ATESv2 (Table 1). This step was added to specifically address limitations with VRI basal area data and is optional for other regions depending on the quality of the forest input data. The final step in producing the ATES classification is to remove isolated islands of pixels smaller than the island filter size. This helps simplify and smooth the output of AutoATES and bridge the scale mismatch between human and automated maps by removing features that would be unlikely to be included in manual ATES maps. For more details on all AutoATESv2.0 processing steps, see Toft et al. (2023).

DEM data are especially prone to smoothing terrain features and underestimating slope angles due to the larger area required to calculate derivatives, such as slope angle and curvature (Hengl and Evans, 2009). For this reason, the direct application of theoretical thresholds from avalanche literature as input parameters for a DEM-based model can lead to systematic errors. As an alternative approach, we used high-quality humangenerated ATES maps to determine the optimal input parameters for automated ATES mapping. This reverse engineering approach uses a grid search method to test a wide range of possible input parameter values and determines the optimal values by quantifying accuracy based on the human ATES maps. The resulting AutoATES model captures some of the local knowledge and experience of human mappers in determining the optimal settings while having the additional benefit of being transparent, replicable, and efficient for largescale mapping. 2.3.1

## 2.3 Reverse engineering with human ATES maps

Approach to localization

Prior versions of AutoATES relied on theoretical thresholds from avalanche literature (Campbell and Gould, 2013; Schweizer and Lütschg, 2001; McClung and Schaerer, 2023; Lied and Bakkehøi, 1980) to determine the slope angle and alpha angle input parameter values. This approach assumes that real-world values captured in the literature are accurately reflected in the DEM data used as input for AutoATES. However, DEMs are a model of real-world terrain and therefore offer an imperfect representation of the real-world terrain characteristics (Fisher and Tate, 2006). Lower-resolution

To generate a validation dataset for this research, we collaborated with three avalanche experts from Avalanche Canada and Parks Canada. The three mappers first produced their own independent ATES maps manually and then collaborated as a group to reach consensus on the most accurate map (Figs. 4 and 5). For a more complete discussion of the methods for generating manual ATES maps, see Statham and Campbell (2023). The three individual ATES maps used to generate the benchmark map had substantial differences based on the interpretation of the mapper. These differences highlight the

Table 2. Forest density reclassification table. Italics indicate values that are reclassified based on forest density and PRA value (adapted from Toft et al., 2023). Initial ATES rating Forest density

PRA extent

Simple (class 1)

Challenging (class 2)

Complex (class 3)

Extreme (class 4)

Open (10)

Class 4 Class 4

Sparse (20)

Moderate (30)

Dense (40)

Figure 4. Connaught Creek study area (12.2 km2 ) ATES benchmark map and individual human maps used to generate the validation dataset. Note that non-avalanche terrain shown here was considered simple terrain for validation.

subjectivity in manual ATES mapping and the challenge of having multiple individuals produce consistent ATES maps. The ATES benchmark maps help to reduce subjectivity and provide an ideal validation dataset for localizing and validating the AutoATES model.

## 2.3.2 Grid search

Building on existing avalanche terrain model research (Bühler et al., 2018; Sykes et al., 2022), we used a grid search approach to test a wide range of possible parameter values for

Figure 5. Bow Summit study area (8.3 km2 ) ATES benchmark map and individual human maps used to generate the validation dataset. Note that non-avalanche terrain shown here was considered simple terrain for validation.

AutoATES. The grid search method uses a set of user-defined default input parameters as a baseline and iterates over one input parameter at a time based on a list of candidate values for each parameter (Table 4). The baseline parameters are then sequentially updated based on the grid search results until the optimal values are reached (Fig. 3). To update the baseline parameters, we started with slope angle thresholds, window size, alpha angle thresholds, forest density thresholds, overhead exposure, and then island filter size. After selecting an updated parameter value, we rerun the grid search before moving to the next parameter. We use a multi-class confusion matrix (Table 3) with the AutoATES output as the predicted values and the rasterized ATES benchmark map as the ground truth values using the Python package scikit-learn (Pedregosa et al., 2011) to determine the accuracy of each grid search iteration. Based on the confusion matrix we summarize the accuracy of each grid search iteration based on the percent of all pixels accurately predicted, the percent of pixels accurately predicted for each ATES class, and the percent of all pixels underpredicted (type I errors) and overpredicted (type II errors). We also calculated the macro-averaged F1 score, precision, and recall, which provide a more nuanced representation of the performance of the classification model compared to overall accuracy and allow for comparison to other modeling domains. We considered both the accuracy statistics from the confusion matrix and visualized the AutoATES output on a map as a larger-scale quality control measure to select the optimal input parameters. We focus on underestimated pixels instead of overestimated pixels because misclassification into a lower

ATES class is a more severe type of error. In cases where the grid search was inconclusive, we chose the best input parameter based on discussions with local avalanche experts from Parks Canada and by comparing the input parameter values between our two study areas. To provide some context for the AutoATES accuracy scores, we compared the three manual ATES maps that were used to create the ATES benchmark map to the final version of the ATES benchmark map. All non-avalanche (0) pixels in the manual maps and benchmark map were converted to simple (1) to facilitate direct comparisons between AutoATES and the human maps, because AutoATES currently does not include non-avalanche (0) terrain. We then used a confusion matrix to calculate the overall accuracy, and the percent of pixels accurately predicted for each ATES class.

## 2.4 DEM sensitivity analysis

The Connaught Creek study area provides an ideal location to examine the effect of different DEM resolutions on our approach to localize AutoATES because it has a variety of DEM data available. For this research we tested a 5 m lidar DTM, 10 m satellite stereo DSM, 17 m national topographic survey-based DSM, and a 26 m free global satellite stereo DSM (Fig. 6). The exact resolutions we report are based on the cell sizes after reprojecting the raw geographic coordinate system DEM data into a UTM coordinate system and may vary depending on latitude. We upsampled the lidar DTM from 1 to 5 m for better computational efficiency and based on prior research demonstrating that a 5 m DEM is sufficient for high-resolution avalanche terrain modeling (Bühler et al., 2011, 2013).

Table 3. Confusion matrix example from grid search accuracy assessment in Bow Summit. Cells below the diagonal indicate underprediction errors (Type I), and cells above the diagonal indicate overprediction errors (Type II). AutoATES n = 12 462 ATES benchmark

Challenging (2) Complex (3) Extreme (4)

Challenging (2)

Complex (3)

Extreme (4)

6698 (96.6 %) 579 (27.5 %) 6 (0.2 %)

208 (3.0 %) 1261 (59.9 %) 460 (17.9 %) 1 (0.1 %)

25 (0.4 %) 266 (12.6 %) 1947 (75.6 %) 236 (27.8 %)

163 (6.3 %) 612 (72.1 %)

Figure 6. Slope angle rasters from the lidar DTM (a), satellite stereo DSM (b), Canadian national DSM (c), and ALOS DSM (d). The wide variety of DEM data illustrate the smoothing effect of lower-resolution input data.

Because the extent of the lidar DTM did not cover the entire area of the Connaught Creek ATES benchmark map, we clipped an area of 0.14 km2 from each of the DEM datasets to provide a consistent comparison. We adjusted the windshelter radius input parameter of the PRA model based on the resolution of each DEM and otherwise used the same input parameters for the PRA model and Flow-Py for all DEM datasets (Toft et al., 2023). To determine the optimal input parameters for each DEM, we applied the same grid search process described previously. 3.1

## Results

Localization of parameters

To determine the optimal input parameters for AutoATES, we performed a grid search using the ALOS 26 m satellite stereo DSM, which is the best available DEM that covers both our Connaught Creek and Bow Summit study areas. Out of the 12 AutoATES input parameters, 5 had identical values

between Bow Summit and Connaught Creek (AAT12, OE23, TREE12, TREE23, ISL_SIZE) (Table 4). Of the remaining seven parameters, six had values that differed by only one step in our grid search. The only parameter with a difference greater than 1 step on the grid search is the overhead exposure threshold between challenging (2) and complex (3) terrain (OE23).

## 3.1.1 Slope angle

Adjusting the slope angle parameters (SAT12, SAT23, SAT34, WIN_SIZE) has the largest overall impact on the output of AutoATES as indicated by the charts in the panels in the top row of Figs. 7 and 8. For the slope angle threshold between simple (1) and challenging (2) (SAT12), we chose to limit the optimized value to 18° despite the grid search indicating that a lower value would improve the accuracy of challenging (2) terrain (Figs. 7 and 8). We made this choice because simple (1) terrain is defined as having slope angles less than 20° with steeper areas of dense forest

Table 4. Optimized AutoATES input parameters based on the ALOS DEM for the Bow Summit and Connaught Creek study areas. Input raster

Input parameter

Range tested

Iterations

Connaught Creek

Bow Summit

Slope angle threshold

SAT12 SAT23 SAT34 WIN_SIZE

15–30° 30–40° 35–50° 1–50

29° 39°

19° 28° 40°

## 1 Alpha angle threshold

AAT12 AAT23

20–28° 28–36°

33°

Overhead exposure

OE12 OE23

0–50 10–75

## 40 Forest density

TREE01 TREE12 TREE23

5–50 10–65 25–80

## 25 Island filter size

ISL_SIZE

5000–50 000 m2

30 000 m2

30 000 m2

(Statham and Campbell, 2023), but allowing AutoATES to decrease the value to 18° allows us to account for the effects of DEM smoothing. Lower SAT12 values cause non-forested alpine terrain with low avalanche exposure to be systematically overpredicted by AutoATES. We believe this type of terrain is underrepresented in our two study areas and therefore not illustrated in our grid search results. Our selection of the SAT23 and SAT34 parameters was primarily driven by slight spikes in overall accuracy for the respective values of Bow Summit and Connaught Creek. We also preferred parameter values that increased the accuracy of challenging (2) terrain, since it has by far the lowest accuracy of the ATES classes. The goal of including the WIN_SIZE input parameter is to filter out small steep terrain features that may have locally steep slope angles, but the overall terrain feature is not large enough to constitute an extreme (4) rating. For Connaught Creek there was a notable increase in overall accuracy when WIN_SIZE was set to 3 due to subtle increases in accuracy for simple (1), challenging (2), and complex (3) despite a decrease in accuracy for extreme (4).

## 3.1.2 Alpha angle

The impact of alpha angle on the output of AutoATES is less significant than slope angle, which can be seen in the lack of variation in overall accuracy and ATES class accuracy across the range of grid search values for AAT12 and AAT23 (Figs. 7 and 8). This is especially true for AAT12, which has a minor impact on accuracy of challenging (2) terrain for Connaught Creek and Bow Summit. This behavior is an artifact of our grid search procedure only varying one input parameter at a time and keeping all others constant. For challenging (2) terrain the spatial extent is similar for alpha angle and overhead exposure. Therefore, the impact of changes in

the alpha angle threshold is muted by the overhead exposure parameters (OE12, OE23) remaining the same. The alpha angle threshold between challenging (2) and complex (3) (AAT23) terrain has more variation across the range of grid search values (Figs. 7 and 8). In both Connaught Creek and Bow Summit, we set AAT23 to improve the accuracy of challenging (2) terrain without significant negative impacts on the overall accuracy or percent of underpredicted pixels. However, there is a proportional decrease in the accuracy of complex (3) terrain.

## 3.1.3 Overhead exposure

Based on the grid search we see no variation in overall accuracy, ATES class accuracy, or percent of underpredicted pixels to determine the optimal threshold between simple (1) and challenging (2) terrain for overhead exposure (OE12). Therefore, we turned to the definitions of ATESv2 for guidance (Statham and Campbell, 2023). Simple (1) terrain is defined as having runout zones with well-defined path boundaries where deposits fan out, crossing low-frequency runout zones, and minimal exposure crossing runouts. Therefore, we decided to set OE12 to 5 out of a possible maximum of 100. This means that overhead exposure could exist, but the average flow velocity and number of overhead start zones that could impact a given pixel are only 5 % of the possible maximum for a given study area. For the overhead exposure threshold between challenging (2) and complex (3) terrain, the grid search illustrates an increase in overall accuracy at the respective values for each study area (Figs. 7 and 8). We also used this parameter as another tool to improve accuracy of challenging (2) terrain but were conscious of the coincident sharp increase in underpredicted pixels, which prevented us from increasing the value any further for both study areas.

Figure 7. Results of the grid search procedure for the Connaught Creek study area. To select optimal parameter values, we considered overall accuracy, percent underpredicted, and balanced accuracy across ATES classes.

## 3.1.4 Forest density thresholds

The grid search provided more definitive results to set the optimal input parameters for forest density in Connaught Creek versus Bow Summit. We see higher values of overall accuracy and increased accuracy in challenging (2) terrain at each of the optimized parameters of TREE01, TREE12, and TREE23 in Connaught Creek. For Bow Summit we altered the value of TREE01 to 10 m2 per hectare based on higher overall accuracy and challenging (2) terrain accuracy. The overall lack of variability in the TREE12 and TREE23 parameters is mostly due to the spatial resolution of the input dataset. The forest data were generated as polygons delineated from aerial photograph interpretation with single values for each attribute assigned for each polygon. This results in a raster layer with limited small-scale variability.

## 3.1.5 Island filter size

Filtering out groups of pixels below the island filter size is beneficial for improving the accuracy of challenging (2) and complex (3) terrain in both study areas. In Bow Summit, it is also beneficial for improving the accuracy of extreme (4) terrain. In both study areas there is a negligible effect on simple (1) terrain. This is due to the fact that most of the small polygons in the ATES Benchmark map are in simple (1) terrain, which are delineated by small clusters of dense forest. The fact that the island filter improves the accuracy of AutoATES is likely due to our use of manual ATES maps as a validation dataset. It is not practical, or the intent of the ATESv2.0 definitions, to evaluate terrain characteristics on a pixel-by-pixel basis when generating manual ATES maps, and therefore a certain degree of smoothing is implicit to the manual mapping process.

Figure 8. Results of the grid search procedure for the Bow Summit study area. To select optimal parameter values, we considered overall accuracy, percent underpredicted, and balanced accuracy across ATES classes.

## 3.2 Accuracy of localized models

The overall accuracy of AutoATES compared to the ATES benchmark maps is 75.1 % for Connaught Creek (Fig. 9, Table 7) and 84.4 % for Bow Summit (Fig. 10, Table 7) using the ALOS DSM for both study areas. There is substantial variation in accuracy across the ATES classes for both study areas. Simple (1) terrain has the highest accuracy rating in Bow Summit (96.6 %) and the second highest accuracy rating for Connaught Creek (80.0 %) (Table 5). In Connaught Creek 20 % of simple (1) terrain is overpredicted by AutoATES, with 15.5 % of those pixels predicted as challenging (2) and 4.5 % predicted as complex (3). The 4.5 % of pixels overpredicted by two classes is primarily due to overestimating runout distance and overhead exposure near the mouth of Connaught Creek at the bottom of the map in Fig. 9. Challenging (2) terrain has the lowest accuracy in both study areas (Table 5) and a relatively large proportion of underpredicted pixels. Examples of underprediction due to

forest extent exist in the central portion of the Connaught Creek map, where the patches of simple (1) terrain in the AutoATES map are much larger than the ATES benchmark map, and in the estimation of treeline in the center right portion of the Bow Summit AutoATES map, where simple (1) terrain extends too far upslope compared to the ATES benchmark map. In addition, simple terrain was identified in alpine areas of Connaught Creek, such as the bottom right of the AutoATES map, which was not captured by the ATES benchmark maps. Complex (3) terrain is the second most accurate class in Bow Summit and the most accurate in Connaught Creek. The rate of underpredicted pixels is much higher in Bow Summit, with 18.1 % of complex (3) terrain being predicted as challenging (2) (17.9 %) or simple (1) (0.2 %). The majority of these underpredicted pixels are due to differences in the estimation of runout or overhead exposure. For example, in the left center portion of Fig. 10, two lobes of complex terrain extend further downslope in the ATES benchmark map.

Figure 9. Automated ATES output from grid search procedure in Connaught Creek study area (a) and ATES benchmark map used for validation (b).

Figure 10. Automated ATES output from grid search procedure in Bow Summit study area (a) and ATES benchmark map used for validation (b).

Table 5. AutoATES accuracy and percentage of underand overclassified pixels by ATES class compared to ATES benchmark maps. ATES class

Bow Summit

Connaught Creek

96.6 3.4

80.0

## 20.0 Challenging (2)

59.9 27.5 12.6

52.8 20.6

## 26.6 Complex (3)

75.6 18.1 6.3

88.1 8.3

## 3.6 Extreme (4)

72.1 27.9

63.9 36.1

n/a: not applicable

Extreme (4) terrain has the second-worst accuracy for both Connaught Creek and Bow Summit and the highest rate of underpredicted pixels for both study areas. In both cases the majority of the underestimated area is localized to a single portion of the map which has relatively lower slope angle values compared to the rest of the extreme (4) terrain. In Connaught Creek the underpredicted area is in the lower right of the ATES benchmark map where extreme terrain extends much further downslope (Fig. 9). In Bow Summit there is an area of extreme (4) terrain in the top center of the ATES benchmark map that is connected to the large cliff section below which is not connected in the AutoATES map.

## 3.2.1 Comparison to manual ATES maps

To get a sense of the overall skill of the AutoATES model, we compare the accuracy metrics to the performance of the three manual ATES maps used to generate the ATES benchmark map. For both Connaught Creek and Bow Summit, the overall accuracy, precision, recall, and F1 macro of AutoATES fall within the range of the three manual maps (Table 6). The average overall accuracy of the manual maps is 84.8 % for Bow Summit and 76.1 % for Connaught Creek compared to 84.4 % and 75.1 % for AutoATES. Taking a closer look at accuracy scores by ATES class, we can see that in simple (1) terrain the manual maps and AutoATES performed better in Bow Summit compared to Connaught Creek (Fig. 11). In challenging (2) terrain, AutoATES was relatively consistent in the two study areas, while the manual maps had higher average accuracy in Connaught Creek versus Bow Summit. In complex (3) terrain, AutoATES performed better in Connaught Creek, while the manual maps have a similar average accuracy between the

two study areas. In extreme (4) terrain, the manual maps generally performed better than AutoATES with higher average accuracy in both study areas.

## 3.3 Effect of DEM resolution

Our DEM sensitivity analysis revealed that the resolution and type of input DEM does not have a large impact on the overall accuracy of the AutoATES model (Fig. 12). The overall accuracies are all within 1.2 percentage points of one another (Table 7), which is a negligible difference given the dramatic variation in accuracy and precision between the DEM inputs. The grid search plots for each DEM, which illustrate the change in accuracy across a range of possible input values, are included in Appendix A. The accuracy scores are very similar between all DEM input datasets for simple (1) and challenging (2) terrain (Table 7). This is at least partially due to the forest input data remaining the same across all DEM versions and therefore limiting the impact of higher-resolution terrain data in forested areas. The lowest-resolution ALOS DSM had the highest accuracy for complex (3) terrain, 2.4 %–6.1 % higher than the other DEM input data. Differences in the lateral spreading of the runout model due to DEM resolution and lower rates of overprediction in extreme (4) terrain are mostly responsible for the improved performance in complex (3) terrain. The higher-resolution DEM data generally performed better in extreme (4) terrain with increases of 4.7 %–14.4 % compared to the ALOS DSM. However, since there is less total area of extreme (4) terrain in the ATES benchmark map and the increased accuracy is accompanied by decreased accuracy in complex (3) terrain, the overall accuracy is still slightly lower. The main differences in the optimized input parameter values across the DEM datasets are in the slope angle thresholds and overhead exposure threshold (OE23) (Table 8). For the slope angle threshold between challenging (2) and complex (3), the lidar DTM has a higher threshold compared to the other DEM data, which can be attributed to a lesser degree of terrain smoothing in the higher-resolution data. Differences in the slope angle threshold between complex (3) and extreme (4) terrain are more difficult to compare directly due to the impact of the increased window size that is used to apply a smoothing filter to the slope angle layer before the extreme (4) slope angle threshold is applied. We determined the optimized values of WIN_SIZE for each DEM based on higher values of overall accuracy in the grid search plots (Appendix A), which are caused by slight increases in accuracy of simple (1) and complex (3) terrain. It is logical that the window size would increase as raster resolution increases to maintain a relatively consistent filtering effect on small terrain features. The actual window sizes, accounting for DEM resolution, are approximately 6000 m2 for the ALOS DSM, 2600 m2 for the CDEM, 17 000 m2 for the stereo DSM, and 22 500 m2 for the lidar DTM.

Table 6. Comparison of AutoATES to manual ATES maps. ATES map

Study area

Overall accuracy

Precision

Recall

F1 macro

AutoATES

84.4 75.1

79.0 73.9

76.1 71.0

77.5

## 71.6 Map 1

80.7 67.9

70.9 66.3

76.3 66.7

72.7

## 66.1 Map 2

76.6 74.3

66.7 81.3

70.0 76.8

67.8

## 76.2 Map 3

97.1 86.0

96.7 87.1

97.1 80.5

96.8 80.4

Figure 11. Performance of AutoATES and three human mappers compared to ATES benchmark map for Connaught Creek (a) and Bow Summit (b) color coded by ATES class simple (green), challenging (blue), complex (black), and extreme (red) terrain.

4.1

## Discussion

Evaluation of localized models

Our primary research objective is to evaluate the accuracy of the AutoATES model against the standard practices of ATES mapping in western Canada. Our reverse engineering approach produced overall accuracies of 75.1 % in Connaught Creek and 84.4 % in Bow Summit. In comparison, three manually generated ATES maps created by avalanche experts have an average accuracy of 76.1 % in Connaught Creek and 84.8 % in Bow Summit. The similarity of the overall accuracy scores, as well as precision, recall, and F1 macro performance metrics (Table 6), demonstrates that the localized versions of AutoATES have comparable skill to human mappers in generating ATES ratings. For a more detailed description of how the development of AutoATESv2.0 has contributed to improved accuracy compared to the original version of AutoATES, see Toft et al. (2023). The large difference in accuracy scores between the two study areas is partially due to the added complexity of the terrain in Connaught Creek, with many smaller drainages and bowls joining together into the main valley. This makes the assessment of overhead exposure and delineation of boundaries between ATES classes more challenging. Another conhttps://doi.org/10.5194/nhess-24-947-2024

tributing factor is the relatively large number of small simple (1) polygons in the Connaught Creek ATES benchmark map that are delineated based on local knowledge of forest characteristics (Fig. 9). The resolution of the VRI forest data used in this research is not sufficient to capture these features, and in some cases the local knowledge captured in the ATES benchmark map differs from the basal area values. The VRI forest data are generated based on a combination of forest sample plots and manual interpretation of aerial imagery (Sandvoss et al., 2005). While these methods are efficient for large-scale mapping and gross estimation of forest characteristics, they do not have adequate resolution in the upper treeline elevations to accurately capture the interaction of avalanches and forest. Accuracy for each ATES class varies by study area, but, overall, challenging (2) terrain has the lowest accuracy and relatively high rates of underpredicted pixels (type I error). In the Bow Summit study area, the individual manual ATES maps also consistently had the lowest accuracy in challenging (2) terrain, indicating that it is difficult to consistently classify for human ATES mappers as well. Underprediction errors are the most consequential for AutoATES due to end users’ interpretation that the terrain is safer than what has been determined in the ATES benchmark map. This is especially important for the delineation of simple (1) and chalNat. Hazards Earth Syst. Sci., 24, 947–971, 2024

Table 7. DEM sensitivity analysis results. DEM input

Overall

Challenging (2)

Complex (3)

Extreme (4)

ALOS 26 m CDEM 17 m

75.1 74.8

80.0 81.2

52.8 53.2

88.1 85.7

63.9

## 68.6 Stereo 10 m

Lidar 5 m

73.9 74.1

78.4 80.7

53.5 53.3

82.0 82.4

78.3 76.2

Figure 12. DEM sensitivity analysis for Connaught Creek study area, showing the spatial patterns between the output have some variation but are largely consistent despite vastly different accuracy of the input DEM data.

lenging (2) terrain because of the risk management implications of how simple terrain is interpreted and applied by backcountry recreationists. The majority of underpredicted pixels in challenging (2) terrain in both study areas are due to the relatively low resolution and precision of the BC VRI and Parks VRI forest datasets. Extreme (4) terrain is another area where AutoATES has high rates of underpredicted pixels and could be substantially improved. Currently slope angle and forest extent are the only parameters used to delineate extreme (4) terrain. One critical element that is not currently captured in AutoATES is terrain exposure. The consequences of falling or being pushed off a steep slope by a small avalanche are critical considerations for extreme (4) terrain, which are not captured by the PRA or Flow-Py models.

## 4.1.1 Differences in localized parameters by study area

Overall, the localized input parameter settings between Bow Summit and Connaught Creek are similar when using the ALOS DSM. Out of 12 input parameters, 5 have the same optimized values for both study areas, 6 differ by only one step in the grid search method, and 1 differs by more than one step in the grid search. For the parameters that differ between the two study areas, the differences are mostly driven by the goal of improving performance in challenging (2) terrain. The two input parameters with the most impact on the accuracy of challenging (2) terrain are OE23 and TREE01 (Figs. 7 and 8). For Bow Summit, lowering the OE23 value to match Connaught Creek would result in a steep decline in accuracy of

challenging (2) terrain and a decrease in overall accuracy of roughly 4 % (Fig. 7). For Connaught Creek, increasing the value of OE23 to match Bow Summit would result in a dramatic increase in the rate of underpredicted pixels (Fig. 8). These localized differences in parameter settings are due to multiple factors including differences in the range of possible overhead exposure values between the two study areas and the potential for slight differences in how the ATES benchmark maps classify challenging terrain in the two study areas. Overhead exposure is calculated as a function of the average of the zδ and cell_counts output of the Flow-Py avalanche runout simulation software (Toft et al., 2023). The zδ layer has a fixed maximum value of 270, which is defined as an input parameter of Flow-Py (D’amboise et al., 2022). However, the cell_counts layer represents the number of release area pixels that could potentially impact a given runout area cell, which can have a wide range of maximum values in areas with multiple large channelized overlapping avalanche paths. For example, the maximum cell_counts value using the ALOS DSM for Connaught Creek is roughly 4000 versus 500 in Bow Summit. In the interest of making the overhead exposure layer more standardized across different types of terrain and with different DEM resolutions, we take the natural log of the cell_counts layer and scale it the range of 0 to 100 before combining it with the zδ layer. However, the resulting overhead exposure layer can still vary considerably depending on the maximum cell_counts value for a given study area. The forest density parameter for determining the threshold between open and sparse forest (TREE01) is also important

Table 8. AutoATES localized input parameters for Connaught Creek by DEM dataset. Input raster

Input parameter

ALOS 26 m

CDEM 17 m

Stereo 10 m

Lidar 5 m

Slope angle threshold

SAT12 SAT23 SAT34 WIN_SIZE

29° 39°

28° 38°

19° 29° 37°

31° 37°

## 30 Alpha angle threshold

AAT12 AAT23

Overhead exposure

OE12 OE23

## 30 Forest density

TREE01 TREE12 TREE23

## 25 Island filter size

ISL_SIZE

30 000

30 000

30 000

35 000

for accurately capturing challenging (2) terrain. This is primarily due to how the ATES rating is adjusted in forested areas after the initial ATES classification step. The basal area threshold to delineate sparse forest is 5 m2 per hectare in Bow Summit and 10 m2 per hectare in Connaught Creek. It is beyond the scope of this article to conduct field site visits to determine whether these parameter differences are due to actual differences in forest character on the ground or due to the variability in the VRI datasets. The Connaught Creek area receives more annual precipitation compared to Bow Summit (Shandro and Haegeli, 2018; Haegeli and McClung, 2007), which could lead to generally denser vegetation. To apply AutoATES in other areas, we recommend users carefully consider the forest data available and ecological climate to accurately set the forest density parameters. The relative consistency of the localized slope angle and alpha angle input parameters is an indication that there are not substantial differences in the slope angle distribution for avalanche release or the runout distance of avalanches between our two study areas (McClung and Mears, 1991; Jamieson et al., 2018). This is likely due to the fact that we are using low-resolution DEM input data and the fact that persistent weak layers are common in both locations. While the common weak layer types and overall snowpack character differ between the two study areas, the shared propensity for development of persistent weak layers and the associated terrain management considerations could lead to the input parameters values being largely similar.

## 4.2 Effect of DEM type and resolution

Our results show that DEM type and resolution have minimal impact on the overall accuracy of AutoATES in Connaught Creek. Using four different DEM datasets ranging from 5 to 26 m resolution, we performed a grid search to optimize the input parameters and found that all DEMs produce ATES rathttps://doi.org/10.5194/nhess-24-947-2024

ings with accuracies of roughly 74.5 % ± 1 % (Table 8). The fact that lower-resolution DEM data performs equally as well as high-resolution DEM data is an advantage for processing AutoATES on large scales and makes the application of the AutoATES model more feasible in different regions worldwide. Prior research has clearly demonstrated that the accuracies of PRA models and runout simulations are sensitive to DEM type and resolution (Brožová et al., 2021, 2020; Bühler et al., 2011, 2013). Therefore, the accuracies of the individual components of the AutoATES model, which include a PRA model and runout model, are assumed to be higher with higher-resolution DEM data. The greater accuracy of highresolution DEM data is also clearly shown by the increased precision in identifying accurate slope angles and terrain features relevant for avalanche release (Fig. 6). One notable difference between the DEM types is the amount of lateral spreading that occurs in channelized terrain features in the Flow-Py runout simulations. For the CDEM and ALOS DSM data, the width of the avalanche runout zones in gully features extends towards the visible trim lines of forested terrain (Fig. 13c–d) indicating that these areas are impacted by avalanches frequently enough to deter growth of forests (McClung and Schaerer, 2023). However, in lidar and stereo DEM data the lateral spreading of the runout in gully features is limited to the width of the incised creek bed (Fig. 13a–b). Prior research has demonstrated that terrain smoothing due to snow loading has a strong impact on avalanche release and runout modeling (Veitinger et al., 2014). Based on this observation we recommend exploring DEM smoothing functions based on snow depth, resampling the DEM to a lower resolution, or adjusting the input parameters of Flow-Py for more realistic runout modeling when using higher-resolution DEM data. In addition, the stereo 10 m DSM has areas with unrealistically steep terrain compared to the other DEM datasets

Figure 13. Effect of DEM resolution on runout simulation in Flow-Py in channelized terrain features. Note the difference in the width of the high-overhead-exposure region in the two gullies and the relationship to the extent of forested terrain.

along the margins of forested terrain. This is a common issue with stereo DSMs, because they are a digital surface model which represents the first reflective surface (i.e., top of forest canopy). These errors do not appear to have a major impact on the overall accuracy for the stereo DSM but are notable in slope angle layers and PRA output and should be considered when using stereo DSM data as input to AutoATES.

## 4.2.1 Simplicity and scale of ATES system

There are two likely high-level causes of the DEM input having no effect on the accuracy of AutoATES. First is the fact that the ATES system is designed around generalizing terrain features into broad categories to simplify end user interpretation of terrain exposure. The nature of the ATES system is to de-emphasize precise measurements of any individual terrain characteristic and focus on a more holistic view of multiple terrain characteristics. Based on that view of the terrain, automated ATES models would benefit more from developing meaningful representations of as many of the terrain characteristics outlined in ATESv2 (Statham and Campbell, 2023) as possible over capturing very high-resolution representations of a few DEM derivatives. This holistic perspective of developing an automated ATES model is in line with our approach to reverse engineer the optimal input parameters. Our goal is not to prescribe what an ATES rating should be based on theoretical understanding of avalanche behavior coupled with easily accessible GIS tools. Instead, we are aiming to extract meaningful thresholds from the work of avalanche experts and develop datasets that represent meaningful terrain characteristics for classifying avalanche terrain. The second likely cause of high-resolution DEM input not improving the performance of AutoATES is due to a mismatch in scale between the automated approach and the ATES benchmark maps, as already pointed out by Larsen et

al. (2020). Human ATES maps are based on polygon features which are created by manually drawing boundaries around terrain features with similar characteristics (Statham and Campbell, 2023). An advantage of this approach is that it simplifies the ATES map into a set of features that are relevant for the scale of backcountry travel in avalanche terrain. The resulting map provides a smooth and clean appearance and focuses on the most important features in the terrain. A disadvantage of this approach is that the drawing of polygon boundaries is highly subjective and relies heavily on the local knowledge and experience of the human mapper. Human maps are also able to consider common travel routes and incorporate overall terrain exposure to capture a bigger picture of recreational use for a given area. For example, mapping an isolated area of simple (1) terrain within an otherwise steep and highly exposed slope is not necessarily meaningful in the big picture because the routes to access that terrain involve exposing yourself to the surrounding slopes. Incorporating the bigger picture of terrain exposure allows human mappers to consider multiple scales, ranging from terrain features to entire basins, when determining ATES ratings (Statham et al., 2018). The current version of AutoATES is not able to incorporate the cumulative exposure of traveling through avalanche terrain and therefore is purely based on the local terrain characteristics. Currently, AutoATES attempts to bridge the gap in scale between human and automated maps by including the island filter function to remove small regions in the AutoATES map. This method is effective at simplifying the output of AutoATES and improving alignment with manual maps but results in a loss of data resolution. A fundamental question in developing automated ATES is whether the aim of matching human maps is really the best way to leverage the advantages of a computer-based system. While AutoATES has the capability to produce much higher-resolution output compared to manual ATES maps due to its ability to calculate terrain char-

acteristics on a pixel-by-pixel basis across large study areas, it would be tedious and impractical for a human ATES mapper to adopt the same approach. This computational advantage could be especially important for zonal ATES mapping where the cumulative hazard across a route is less important than grouping regions with similar characteristics within a larger basin.

## 4.3 Limitations

This research aims to evaluate the performance of the ATES classification portion of the AutoATES model and does not attempt to validate the PRA model and Flow-Py runout model in a robust way. Future research using local avalanche cadaster information could test how changes in the input parameters of the PRA model and runout model impact the overall accuracy of AutoATES. Of particular interest is how the PRA model and runout model perform in maritime snow climates, which have so far not been widely tested (D’amboise et al., 2022; Neuhauser et al., 2020). The study areas selected for this research are both regions with relatively high-elevation peaks, steep terrain, and relatively small areas of forested terrain. This terrain is largely representative of the type of mountainous terrain that backcountry skiers recreate in, but it is not necessarily representative of terrain that is favored by other winter recreationists like snowmobilers, snowshoers, hikers, or cross-country skiers. Further validation is necessary in areas that are largely non-avalanche (0) terrain or simple (1) terrain with occasional avalanche paths.

## 4.4 Practical applications

AutoATES was developed as a tool for large-scale automated terrain mapping which can provide avalanche terrain information for much larger swaths of mountainous terrain than previously possible. Using AutoATES effectively requires knowledge of the local snow climate and careful consideration of available DEM and forest input data. AutoATES maps can be used either as a first draft to be manually revised by local experts or as a stand-alone product after quality control with local avalanche experts. Despite the recommendation of vetting the output of AutoATES maps with local experts before release to the public, the automated system still provides massive improvements in efficiency compared to traditional manual mapping methods. Localizing and validating AutoATES is dependent on the input datasets available. This research uses forest data that likely differ from data available in other provinces or countries. Additional validation and testing of forest input parameters for both the PRA model and ATES classification input parameters is necessary if applying AutoATES in regions with different types of forest data available. For those interested in applying AutoATES in new study areas without validation datasets available to localize the

model, we recommend starting with the default input parameters presented in Toft et al. (2023). This research has shown that the most likely areas for errors in AutoATES are around treeline elevations where forest datasets may not accurately capture the extent and character of forested terrain. From an end user perspective these are critical areas to capture accurately because of the frequent use of forested terrain under low-visibility conditions or during periods with elevated avalanche hazard. We recommend biasing AutoATES toward overpredicting the ATES rating in these cases so that the risk management practices of end users are biased towards being more conservative. The research presented in this paper has shown that the TREE01 and OE23 parameters are critical for the accuracy of challenging (2) terrain. We recommend testing a range of input parameters and consulting local avalanche experts to help identify appropriate thresholds to define simple (1) and challenging (2) terrain. When applying AutoATES in terrain with isolated or small avalanche paths, especially in largely forested terrain, the island filter size is an important parameter to control which features are filtered out. For our study areas the median polygon areas from the ATES benchmark maps are 114.2 ha for non-avalanche (0), 2.7 ha for simple (1), 49.0 ha for challenging (2), 407.9 ha for complex (3), and 16.0 ha for extreme (4). In comparison the optimized AutoATES island filter size is 30 000 m2 or 3.0 ha for both Connaught Creek and Bow Summit using the ALOS DSM. Based on the substantially smaller median size of polygons in simple (1) terrain, it could be advantageous to decrease the island filter size if applying AutoATES in largely forested terrain. The fact that low-resolution DEM data produce AutoATES maps with equivalent accuracy is an advantage for generating ATES maps on large spatial scales. The most computationally expensive component of the AutoATES model chain is the Flow-Py runout model. The computation resources required to process Flow-Py increases as a function of the surface area of the raster cell size, so a 5 m DEM (25 m2 ) would take roughly 4 times longer to process compared to a 10 m DEM (100 m2 ) for the same study area. We recommend using the ALOS global DSM in areas without higher-resolution data available.

## Conclusions

This research aimed to validate and localize a model for generating automated ATES ratings against professional ATES maps in western Canada and evaluate the impact of different DEM input data. The validation and localization utilized a grid search method to determine the optimal input parameters for two study areas: Bow Summit in Banff National Park, Alberta, and Connaught Creek in Glacier National Park, British Columbia. The results demonstrate that the accuracy of AutoATES ranges from 75.1 % to 84.4 % for the two study areas, respectively, as compared to ATES benchmark maps creNat. Hazards Earth Syst. Sci., 24, 947–971, 2024

ated by three local avalanche experts. In comparison to the three individual manual ATES maps, AutoATES was within 1 percentage point of the average overall accuracy in both study areas. DEM resolution had surprisingly little effect on the output of AutoATES based on four input DEMs in the Connaught Creek study area ranging from 5 to 26 m resolution. The overall accuracy compared to the ATES benchmark map is 74.5 %, ±1 % for all DEMs. Further testing in different snow climates and ecological regions is required to fully understand the best practices for applying AutoATES. Future research should aim to further validate the AutoATES model by specifically validating the PRA model and runout simulation tool Flow-Py. Significant improvements in accuracy and consistency in forested areas are possible with higher-resolution forest input data, such as a satellite remote sensing land cover classification or lidar (Bebi et al., 2021; Bühler et al., 2022; Sykes et al., 2022). Including a metric for terrain exposure which captures the consequences of falling (Harvey et al., 2018) could complement the avalanche runout exposure metrics currently used in AutoATES, especially for improving accuracy in extreme (4) terrain. Finally, further development of the AutoATES classification model to consider alternative classification methods such as fuzzy membership models (Veitinger et al., 2016) or machine learning models could improve accuracy and make future validation efforts more nuanced at highlighting areas where the model has high uncertainty. A central question in validating automated ATES methods is whether manually generated ATES maps truly represent the gold standard that automated maps should aim for. The ability of AutoATES to classify terrain on a pixel-by-pixel basis across large swaths of mountainous terrain based on a meaningful set of terrain characteristics far exceeds the computational ability of human mappers. Automated maps have the potential to outperform human maps in terms of precision, replicability, and the scale that the output can be presented.

An alternative to purely automated ATES mapping is to leverage the computational efficiency and precision of AutoATES to generate a first draft map which is then updated based on interpretation of local experts. Combining the strengths of automated and manual mapping methods provides the optimal trade-off between efficiency and capturing local expertise. Producing ATES maps in this manner could also provide further validation datasets to continue improving AutoATES by characterizing the differences between the purely automated maps and the manually adjusted versions. To determine the best practices for ATES mapping in the future, we should consider how to improve end users’ ability to make informed risk management decisions based on the terrain characteristics and current avalanche hazard conditions. Further research is required to test how end users interpret ATES maps and what characteristics help them make appropriate assessments of avalanche terrain. AutoATES has demonstrated the ability to classify terrain with similar accuracy to human experts, which presents an opportunity to redefine how ATES ratings are generated and applied. Currently, maps are only available for high-use areas where resources exist to offset the time and cost of manual mapping. AutoATES opens up the opportunity to create low-cost avalanche terrain information across large areas of mountainous terrain.

## Appendix A

Figure A1. Grid search plot for the Canadian 17 m DEM in Connaught Creek.

Figure A2. Grid search plots for stereo 10 m DSM in Connaught Creek.

Figure A3. Grid search plots for lidar 5 m DTM in Connaught Creek.

Code and data availability. The data to replicate the methods in this article are available in our Open Science Framework repository (https://doi.org/10.17605/OSF.IO/ZXJW5, Sykes et al., 2023). AutoATES is open-source, and the model code is available via Zenodo (https://doi.org/10.5281/zenodo.10712035, Toft et al., 2024).

Author contributions. HT was the creator of AutoATES and continues to maintain and develop it. JS contributes to maintenance and development of AutoATES and carried out the validation and localization analysis with support from PH. GS developed the ATES and ATESv2 models and helped create the validation dataset for this research with support from Avalanche Canada and Parks Canada. JS prepared the manuscript with PH as the primary editor. All coauthors contributed to the final manuscript.

Competing interests. At least one of the (co-)authors is a member of the editorial board of Natural Hazards and Earth System Sciences. The peer-review process was guided by an independent

editor, and the authors also have no other competing interests to declare.

Disclaimer. Publisher’s note: Copernicus Publications remains neutral with regard to jurisdictional claims made in the text, published maps, institutional affiliations, or any other geographical representation in this paper. While Copernicus Publications makes every effort to include appropriate place names, the final responsibility lies with the authors.

Acknowledgements. The study areas of this research are located on the ancestral and unceded territories of Canadian First Nations, including those of the Blackfoot, Ktunaxa, Metis, Okanagan, Secwépemc, Sinixt, Stoney, and Tsuut’ina people. We wish to acknowledge our collaborators on this research from Avalanche Canada and Parks Canada, specifically Karl Klassen for the initial motivation for the research. Thanks to Andrew Schauer from Chugach National Forest Avalanche Center for his contributions to-

wards the development of AutoATES and feedback on this article. The NSERC Industrial Research Chair in Avalanche Risk Management at Simon Fraser University is financially supported by Canadian Pacific Railway, HeliCat Canada, Mike Wiegele Helicopter Skiing, and the Canadian Avalanche Association. The research program receives additional support from Avalanche Canada and the Avalanche Canada Foundation.

Financial support. This research was funded by the Government of Canada Natural Sciences and Engineering Research Council via the NSERC Industrial Research Chair in Avalanche Risk Management at Simon Fraser University (grant no. IRC/515532-2016).

Review statement. This paper was edited by Sven Fuchs and reviewed by Marc Adams and Zachary Miller.

## References

Avalanche Canada: Avalanche Canada 2022 Annual Report, 38– 39 pp., https://avalanche.ca/about/annual-reports (last access: 15 June 2023), 2022. Avalanche Canada: Trip Planner https://www.avalanche.ca/ planning/trip-planner, last access: 11 May 2023. Bebi, P., Kulakowski, D., and Rixen, C.: Snow avalanche disturbances in forest ecosystems – State of research and implications for management, Forest Ecol. Manag., 257, 1883–1892, https://doi.org/10.1016/J.FORECO.2009.01.050, 2009. Bebi, P., Bast, A., Helzel, K., Schmucki, G., Brozova, N., and Bühler, Y.: Avalanche Protection Forest: From Process Knowledge to Interactive Maps, in: Protective forests as Ecosystem-based solution for Disaster Risk Reduction (ECO-DRR), IntechOpen, https://doi.org/10.5772/intechopen.99514, 2021. Brožová, N., Fischer, J. T., Bühler, Y., Bartelt, P., and Bebi, P.: Determining forest parameters for avalanche simulation using remote sensing data, Cold Reg. Sci. Technol., 172, 102976, https://doi.org/10.1016/j.coldregions.2019.102976, 2020. Brožová, N., Baggio, T., D’Agostino, V., Bühler, Y., and Bebi, P.: Multiscale analysis of surface roughness for the improvement of natural hazard modelling, Nat. Hazards Earth Syst. Sci., 21, 3539–3562, https://doi.org/10.5194/nhess-21-3539-2021, 2021. Bühler, Y., Christen, M., Kowalski, J., and Bartelt, P.: Sensitivity of snow avalanche simulations to digital elevation model quality and resolution, Ann. Glaciol., 52, 72–80, https://doi.org/10.3189/172756411797252121, 2011. Bühler, Y., Kumar, S., Veitinger, J., Christen, M., Stoffel, A., and Snehmani: Automated identification of potential snow avalanche release areas based on digital elevation models, Nat. Hazards Earth Syst. Sci., 13, 1321–1335, https://doi.org/10.5194/nhess13-1321-2013, 2013. Bühler, Y., von Rickenbach, D., Stoffel, A., Margreth, S., Stoffel, L., and Christen, M.: Automated snow avalanche release area delineation – validation of existing algorithms and proposition of a new object-based approach for large-scale hazard indication mapping, Nat. Hazards Earth Syst. Sci., 18, 3235–3251, https://doi.org/10.5194/nhess-18-3235-2018, 2018.

Bühler, Y., Bebi, P., Christen, M., Margreth, S., Stoffel, L., Stoffel, A., Marty, C., Schmucki, G., Caviezel, A., Kühne, R., Wohlwend, S., and Bartelt, P.: Automated avalanche hazard indication mapping on a statewide scale, Nat. Hazards Earth Syst. Sci., 22, 1825–1843, https://doi.org/10.5194/nhess22-1825-2022, 2022. Campbell, C. and Gould, B.: A proposed practical model for zoning with the Avalanche Terrain Exposure Scale, in: Proceedings International Snow Science Workshop, Grenoble, France, 7–11 October 2013, https://arc.lib.montana.edu/snow-science/item/1985 (last access: 4 March 2024), 2013. Campbell, C. and Marshall, P.: Mapping Exposure to Avalanche Terrain, in: Proceedings of International Snow Science Workshop, Lake Tahoe, CA, USA, 17–22 October 2010, https://arc. lib.montana.edu/snow-science/item/442 (last access: 4 March 2024), 2010. Colorado Avalanche Information Center: Statistics and Reporting https://avalanche.state.co.us/accidents/statistics-and-reporting/, last access: 27 April 2020. D’amboise, C. J. L., Neuhauser, M., Teich, M., Huber, A., Kofler, A., Perzl, F., Fromm, R., Kleemayr, K., and Fischer, J.-T.: FlowPy v1.0: a customizable, open-source simulation tool to estimate runout and intensity of gravitational mass flows, Geosci. Model Dev, 15, 2423–2439, https://doi.org/10.5194/gmd-152423-2022, 2022. Fisher, P. F. and Tate, N. J.: Causes and consequences of error in digital elevation models, Progress in Physical Geography: Earth and Environment, 30, 467–489, https://doi.org/10.1191/0309133306pp492ra, 2006. Gavaldà, J., Moner, I., and Bacardit, M.: Integrating the ATES into the avalanche information in Aran Valley (Central Pyrenees), in: Proceedings International Snow Science Workshop, Grenoble, France, 7–11 October 2013, 381–384, https://arc.lib.montana. edu/snow-science/item/1984 (last access: 4 March 2024), 2013. Hägeli, P. and McClung, D. M.: Avalanche characteristics of a transitional snow climate – Columbia Mountains, British Columbia, Canada, Cold Reg. Sci. Technol., 37, 255–276, https://doi.org/10.1016/S0165-232X(03)00069-7, 2003. Haegeli, P. and McClung, D. M.: Expanding the snowclimate classification with avalanche-relevant information: Initial description of avalanche winter regimes for southwestern Canada, J. Glaciol., 53, 266–276, https://doi.org/10.3189/172756507782202801, 2007. Harvey, S., Schmudlach, G., Buhler, Y., Durr, L., Stoffel, A., and Christen, M.: Avalanche Terrain Maps for Backcountry Skiing in Switzerland, in: Proceedings International Snow Science Workshop, Innsbruck, Austria, 7–12 October 2018, 1625–1631, https: //arc.lib.montana.edu/snow-science/item.php?id=2833 (last access: 4 March 2024), 2018. Hengl, T. and Evans, I. S.: Chapter 2 Mathematical and Digital Models of the Land Surface, in: Developments in Soil Science, Vol. 33, Elsevier, 31–63, https://doi.org/10.1016/S01662481(08)00002-0, 2009. Jamieson, B., Jones, A., and Sinickas, A.: Statistical runout estimation, in: Planning Method for Assessing and Mitigating Snow Avalanche Risk, Canadian Avalanche Association, 79–95, ISBN 978-1-926497-02-0, 2018.

Jamieson, Bruce., Haegeli, P., and Gauthier, D.: Avalanche accidents in Canada, Canadian Avalanche Association, ISBN 978-09866597-4-4, 2010. Kramm, T. and Hoffmeister, D.: Evaluation of digital elevation models for geomorphometric analyses on different scales for Northern Chile, The International Archives of the Photogrammetry, Remote Sensing and Spatial Information Sciences, XLII2/W13, 1229–1235, https://doi.org/10.5194/isprs-archives-XLII2-W13-1229-2019, 2019. Larsen, H. T., Hendrikx, J., Slåtten, M. S., and Engeset, R. V.: Developing nationwide avalanche terrain maps for Norway, Nat. Hazards, 103, 2829–2847, https://doi.org/10.1007/s11069-02004104-7, 2020. Lied, K. and Bakkehøi, K.: Empirical Calculations of Snow-Avalanche Run-out Distance Based on Topographic Parameters, J. Glaciol., 26, 165–177, https://doi.org/10.3189/S0022143000010704, 1980. McClung, D. M. and Mears, A. I.: Extreme value prediction of snow avalanche runout, Cold Reg. Sci. Technol., 19, 163–175, 1991. McClung, D. and Schaerer, P. A. : The avalanche handbook, 4th edn., Mountaineers Books, 368 pp., ISBN 978-1-68051-539-8, 2023. Ministry of Sustainable Resource Management: The B.C. Land Cover Classification Scheme, https://www.crownpub.bc. ca/Product/Details/7680001767_S (last access: 4 March 2024), 2002. Mock, C. J. and Birkeland, K. W.: Snow Avalanche Climatology of the Western United States Mountain Ranges, B. Am. Meteorol. Soc., 81, 2367–2392, https://doi.org/10.1175/15200477(2000)081<2367:SACOTW>2.3.CO;2, 2000. Neuhauser, M., D’Amboise, C., Teich, M., and Fischer, J. T.: FlowPy: Identifying protection forests and their effects on gravitational natural hazard processes on a regional scale, EGU General Assembly 2020, Online, 4–8 May 2020, EGU2020-21938, https://doi.org/10.5194/egusphere-egu2020-21938, 2020. Parks Canada: Avalanche terrain ratings – Mountain safety, https://parks.canada.ca/pn-np/mtn/ securiteenmontagne-mountainsafety/avalanche/echelle-ratings, last access: 11 May 2023. Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M., Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M., Perrot, M., and Édouard, D.: Scikit-learn: Machine Learning in Python, J. Mach. Learn. Res., 12, 2825–2830, 2011. Pielmeier, C., Silbernagel, D., Dürr, L., and Stucki, T.: Applying the Avalanche Terrain Exposure Scale in the Swiss Jura Mountains, in: Proceedings International Snow Science Workshop, Banff, Canada, 7–11 October 2014, https://arc.lib.montana.edu/ snow-science/item/2170 (last access: 4 March 2024), 2014. Sandvoss, M., McClymont, B., and Farnden, C.: User’s Guide to VRI, Timberline Forest Inventory Consultants, https://www. for.gov.bc.ca/hfd/library/documents/bib106996.pdf (last access: 4 March 2024), 2005. Schweizer, J. and Lütschg, M.: Characteristics of human-triggered avalanches, Cold Reg. Sci. Technol., 33, 147–162, 2001. Shandro, B. and Haegeli, P.: Characterizing the nature and variability of avalanche hazard in western Canada, Nat. Hazards Earth Syst. Sci., 18, 1141–1158, https://doi.org/10.5194/nhess18-1141-2018, 2018.

Sharp, E., Haegeli, P., and Welch, M.: Patterns in the exposure of ski guides to avalanche terrain, in: Proceedings International Snow Science Workshop, Innsbruck, Austria, 7–12 October 2018, https://arc.lib.montana.edu/snow-science/item/2839 (last access: 4 March 2024), 2018. Statham, G. and Campbell, C.: The Avalanche Terrain Exposure Scale v.2, in: Proceedings International Snow Science Workshop, Bend, OR, USA, 9–13 October 2023, https://arc.lib.montana. edu/snow-science/item/2939 (last access: 4 March 2024), 2023. Statham, G., Mcmahon, B., and Tomm, I.: The Avalanche Terrain Exposure Scale, in: Proceedings International Snow Science Workshop, Telluride, CO, USA, 1–6 October 2006, 491– 497, https://arc.lib.montana.edu/snow-science/item/970 (last access: 4 March 2024), 2006. Statham, G., Haegeli, P., Birkeland, K. W., Greene, E., Israelson, C., Tremper, B., Stethem, C., Mcmahon, B., White, B., and Kelly, J.: The North American Public Avalanche Danger Scale, in: International Snow Science Workshop, Lake Tahoe, CA, USA, 17–22 October 2010, 465–469, https://arc.lib.montana. edu/snow-science/item/353 (last access: 4 March 2024), 2010. Statham, G., Haegeli, P., Greene, E., Birkeland, K., Israelson, C., Tremper, B., Stethem, C., McMahon, B., White, B., and Kelly, J.: A conceptual model of avalanche hazard, Nat. Hazards, 90, 663–691, https://doi.org/10.1007/s11069-017-3070-5, 2018. Sykes, J., Haegeli, P., and Bühler, Y.: Automated snow avalanche release area delineation in data-sparse, remote, and forested regions, Nat. Hazards Earth Syst. Sci., 22, 3247–3270, https://doi.org/10.5194/nhess-22-3247-2022, 2022. Sykes, J., Larsen, H. T., and Haegeli, P.: Automated Avalanche Terrain Exposure Scale (ATES) mapping – Local validation and optimization in Western Canada – Data and Code, OSFHome [data set and code], https://doi.org/10.17605/OSF.IO/ZXJW5, 2023. Techel, F., Jarry, F., Kronthaler, G., Mitterer, S., Nairz, P., Pavšek, M., Valt, M., and Darms, G.: Avalanche fatalities in the European Alps: long-term trends and statistics, Geogr. Helv., 71, 147–159, https://doi.org/10.5194/gh-71-147-2016, 2016. Toft, H. B., Sykes, J., Schauer, A., Hendrikx, J., and Hetland, A.: AutoATES v2.0: Automated avalanche terrain exposure scale mapping, Nat. Hazards Earth Syst. Sci. Discuss. [preprint], https://doi.org/10.5194/nhess-2023-114, in review, 2023. Toft, H., Sykes, J., and Schauer, A.: AutoATESv2.0, Zenodo [code], https://doi.org/10.5281/zenodo.10712035, 2024. Veitinger, J., Sovilla, B., and Purves, R. S.: Influence of snow depth distribution on surface roughness in alpine terrain: a multi-scale approach, The Cryosphere, 8, 547–569, https://doi.org/10.5194/tc-8-547-2014, 2014. Veitinger, J., Purves, R. S., and Sovilla, B.: Potential slab avalanche release area identification from estimated winter terrain: a multiscale, fuzzy logic approach, Nat. Hazards Earth Syst. Sci., 16, 2211–2225, https://doi.org/10.5194/nhess-16-2211-2016, 2016. Viglietti, D., Letey, S., Motta, R., Maggioni, M., and Freppaz, M.: Snow avalanche release in forest ecosystems: A case study in the Aosta Valley Region (NW-Italy), Cold Reg. Sci. Technol., 64, 167–173, https://doi.org/10.1016/J.COLDREGIONS.2010.08.007, 2010.
