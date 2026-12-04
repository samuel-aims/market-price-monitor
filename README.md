# GROUP MEMBERS 
# Ines MBABAZI
# Samuel NSHIMIYIMANA
# Emmanuel Ayipey
# Rita KATUNGE MWENDE
# Noah Rofiat O.
# Moeda Oratile 

# Food Market Price Monitor (Rwanda & Uganda)
Automated weekly pipeline that fetches WFP market prices from HDX for Rwanda and Uganda, standardises units to price per kg, flags MoM price spikes above 15%, saves CSVs and charts to outputs/, and emails deduplicated alerts.


## Setup & Usage
1. Install dependencies: pip install -r requirements.txt
2. Copy .env.example to .env and add your Gmail App Password.
3. Run: python market_monitor.py
