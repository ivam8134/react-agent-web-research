"""Per-question data transcribed from results/results_agent_30.csv and results/results_baseline_30.csv
(manual_correct, human_score, steps, tools_used) and saved_at timestamps of results/agent_traces_30.jsonl."""
TYPES = ["factual"]*10 + ["comparative"]*10 + ["multi-hop"]*10
AG_OK  = [1,1,1,1,1,1,1,0,1,1, 0,1,1,0,1,1,1,1,1,1, 1,0,1,1,1,1,1,1,0,0]
BA_OK  = [0,0,1,1,1,0,1,1,1,0, 0,1,1,1,0,0,0,0,1,0, 0,0,1,1,0,0,0,0,0,1]
AG_HS  = [5,4,5,5,5,4,5,1,5,3, 1,4,4,2,3,3,4,3,5,3, 3,2,4,3,5,5,4,4,2,2]
BA_HS  = [2,2,5,5,5,2,5,5,5,2, 2,5,5,5,2,1,1,1,5,2, 2,2,5,5,2,2,1,2,2,5]
STEPS  = [2,2,2,2,2,4,3,6,3,5, 5,6,4,7,6,8,4,8,4,8, 8,8,6,8,3,2,4,6,6,2]
TOOLS  = ["search","search","search","search","search","search search read","search read","search read read calc","search search","calc calc",
 "calc search read","search search calc","search search calc","search search calc search","search search calc calc","search search calc calc calc search",
 "search calc search","search search search search search calc calc","search search calc","search search search calc calc",
 "search search read read calc","search search read","search search search search read","search search read calc search read search","search search",
 "search","search search","search search calc calc","search search calc read","search"]
EXPECT_CALC = [0]*9+[1]+[0]*8+[1]+[0]*8+[1,1]+[0]
SAVED = ["23:34:47","23:35:40","23:37:13","23:38:48","23:42:53","23:46:15","23:49:04","23:58:27","00:00:50","00:02:11",
"00:06:27","00:10:55","00:19:07","00:27:40","00:31:39","00:36:19","00:40:49","00:44:26","00:49:42","00:53:36",
"00:59:07","01:06:00","01:12:01","01:16:10","01:17:23","01:18:11","01:22:31","01:25:43","01:29:28","01:31:45"]
SHORT = ["Attention: arXiv year","ReAct arXiv ID","Capital of Burkina Faso","Atomic no. of tungsten","Director of Parasite","LoRA acronym","Longest river in Africa",
"Algeria independence year","ISO code of Algeria","23\\% of 1840","Area: Algeria vs Argentina","Higher: Everest vs K2","Longer: Danube vs Rhine",
"Older: Harvard vs Oxford","Population: Canada vs Australia","Diameter: Uranus vs Neptune","Earlier: Statue of Liberty vs Eiffel","Area: Japan vs Italy",
"Atomic no. Au minus Ag","Earlier: Python vs Java","Capital of 2022 WC winner","Birth country of Hugo","River through Budapest","Currency of 2016 Olympics host",
"Capital of 2018 WC host","Author of The Shining","US president at Berlin Wall fall","Years: Attention to ReAct","sqrt of independence year","City of Mona Lisa museum"]
EXPECTED = ["2017","2210.03629","Ouagadougou","74","Bong Joon-ho","Low-Rank Adapt.","Nile","1962","DZ","423.2","Argentina","Everest","Danube","Oxford","Canada","Uranus","Statue of Liberty","Japan","32","Python","Buenos Aires","France","Danube","Brazilian real","Moscow","Stephen King","G. H. W. Bush","5","44.3","Paris"]

# Second baseline (search once, answer once): results/results_baseline_search_30.csv
SB_OK  = [1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 1, 0, 0, 1]
SB_HS  = [5, 5, 5, 5, 5, 5, 5, 5, 5, 2, 5, 5, 5, 5, 5, 5, 5, 5, 2, 5, 2, 5, 5, 2, 5, 5, 5, 2, 2, 5]
