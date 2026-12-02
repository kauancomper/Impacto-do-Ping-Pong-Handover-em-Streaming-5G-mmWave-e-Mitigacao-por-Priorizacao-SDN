/*
 * Tema 1 - Impacto do ping-pong handover em streaming 5G mmWave (FR2) com SDN.
 *
 *   [Servidor de video + trafego concorrente] --CSMA 1G-- [Switch OpenFlow 1.3] --CSMA (gargalo)-- [PGW/EPC]
 *                                                              |                                      |
 *                                                      [Controlador SDN]               S1-U/X2 -- 6 gNBs (28 GHz, UMi)
 *                                                                                                     ))) UEs moveis
 *
 * Cenario 0 (baseline): o switch e um learning switch (OFSwitch13LearningController).
 * Cenario 1 (sdn)     : o controlador instala regras por porta UDP: o video (portas 5000+i)
 *                       vai para a fila de prioridade 0; o restante do UDP (trafego concorrente)
 *                       vai para a fila 1 e passa por um meter que limita sua vazao agregada.
 *
 * Saidas (em --outDir): sd_ue<i>, rd_ue<i> (EvalVid), flows.csv (FlowMonitor), ho.csv
 * (eventos de handover), radio.csv (serie temporal por UE: SINR, RSRP, RSRQ, MCS, celula),
 * summary.txt (parametros).
 */
#include "ns3/antenna-module.h"
#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/csma-module.h"
#include "ns3/evalvid-client-server-helper.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/mobility-module.h"
#include "ns3/network-module.h"
#include "ns3/nr-module.h"
#include "ns3/ofswitch13-module.h"

#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <sys/stat.h>
#include <vector>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("PingPongSdnEvalvid");

// ===================== Controlador SDN (cenario 1) =====================
class VideoQosController : public OFSwitch13LearningController
{
  public:
    static TypeId GetTypeId()
    {
        static TypeId tid = TypeId("ns3::VideoQosController")
                                .SetParent<OFSwitch13LearningController>()
                                .SetGroupName("OFSwitch13")
                                .AddConstructor<VideoQosController>();
        return tid;
    }

    void Configure(std::vector<uint16_t> videoPorts, uint32_t bgMeterKbps, uint32_t bgBurstKb)
    {
        m_videoPorts = std::move(videoPorts);
        m_bgMeterKbps = bgMeterKbps;
        m_bgBurstKb = bgBurstKb;
    }

  protected:
    void HandshakeSuccessful(Ptr<const RemoteSwitch> swtch) override
    {
        OFSwitch13LearningController::HandshakeSuccessful(swtch);
        uint64_t dp = swtch->GetDpId();

        // Meter do trafego concorrente: descarta o que exceder a taxa reservada ao best-effort.
        // m_bgMeterKbps == 0 desliga o meter (so prioridade de fila).
        std::ostringstream m;
        if (m_bgMeterKbps > 0)
        {
            if (m_bgBurstKb > 0)
                m << "meter-mod cmd=add,flags=5,meter=1 drop:rate=" << m_bgMeterKbps
                  << ",burst=" << m_bgBurstKb;
            else
                m << "meter-mod cmd=add,flags=1,meter=1 drop:rate=" << m_bgMeterKbps;
            DpctlExecute(dp, m.str());
        }

        // Video (UDP, porta de origem = porta do servidor EvalVid) -> fila 0 (alta prioridade).
        // Porta 2 = lado do servidor, porta 1 = lado do PGW (downlink).
        for (uint16_t p : m_videoPorts)
        {
            std::ostringstream f;
            f << "flow-mod cmd=add,table=0,prio=1000 in_port=2,eth_type=0x0800,ip_proto=17,udp_src="
              << p << " apply:queue=0,output=1";
            DpctlExecute(dp, f.str());
        }
        // Demais UDP do servidor (trafego concorrente) -> fila 1 + meter.
        DpctlExecute(dp,
                     std::string("flow-mod cmd=add,table=0,prio=500 in_port=2,eth_type=0x0800,ip_proto=17 ") +
                         (m_bgMeterKbps > 0 ? "meter:1 " : "") + "apply:queue=1,output=1");
    }

  private:
    std::vector<uint16_t> m_videoPorts;
    uint32_t m_bgMeterKbps{0};
    uint32_t m_bgBurstKb{0};
};
NS_OBJECT_ENSURE_REGISTERED(VideoQosController);

// ===================== Estatisticas de radio =====================
struct RadioBin
{
    double sinrSum{0}; uint32_t sinrN{0};
    double rsrpSum{0}; double rsrqSum{0}; uint32_t rsrpN{0};
    double mcsSum{0}; uint32_t mcsN{0};
    int cell{-1};
};
static const double kBin = 0.1;
static std::vector<std::vector<RadioBin>> g_radio;     // [ue][bin]
static std::map<uint32_t, uint32_t> g_nodeToUe;         // nodeId -> indice do UE
static std::ofstream g_hoFile;
static uint32_t g_hoCount = 0;
static std::map<std::string, uint64_t> g_cnt;
static void CountPkt(std::string name, Ptr<const Packet>) { g_cnt[name]++; }

static uint32_t UeFromContext(const std::string& ctx)
{
    // contexto: "/NodeList/<id>/DeviceList/..."
    size_t p = ctx.find("/NodeList/") + 10;
    uint32_t id = std::stoul(ctx.substr(p, ctx.find('/', p) - p));
    auto it = g_nodeToUe.find(id);
    return it == g_nodeToUe.end() ? 9999 : it->second;
}
static RadioBin* Bin(uint32_t ue)
{
    if (ue >= g_radio.size()) return nullptr;
    size_t b = static_cast<size_t>(Simulator::Now().GetSeconds() / kBin);
    if (b >= g_radio[ue].size()) return nullptr;
    return &g_radio[ue][b];
}
static void OnSinr(std::string ctx, uint16_t cellId, uint16_t, double sinr, uint16_t)
{
    if (RadioBin* b = Bin(UeFromContext(ctx))) { b->sinrSum += 10.0 * std::log10(sinr); b->sinrN++; (void)cellId; }
}
static void OnMeas(std::string ctx, uint16_t, uint16_t cellId, double rsrp, double rsrq, bool serving, uint8_t)
{
    if (!serving) return;
    if (RadioBin* b = Bin(UeFromContext(ctx))) { b->rsrpSum += rsrp; b->rsrqSum += rsrq; b->rsrpN++; b->cell = cellId; }
}
static void OnCqi(std::string ctx, uint16_t, uint8_t, uint8_t mcs, uint8_t)
{
    if (RadioBin* b = Bin(UeFromContext(ctx))) { b->mcsSum += mcs; b->mcsN++; }
}
static void OnHoStart(std::string ctx, uint64_t imsi, uint16_t cellId, uint16_t, uint16_t target)
{
    g_hoFile << std::fixed << std::setprecision(4) << Simulator::Now().GetSeconds() << ","
             << UeFromContext(ctx) << "," << imsi << ",start," << cellId << "," << target << "\n";
}
static void OnHoEnd(std::string ctx, uint64_t imsi, uint16_t cellId, uint16_t)
{
    g_hoCount++;
    g_hoFile << std::fixed << std::setprecision(4) << Simulator::Now().GetSeconds() << ","
             << UeFromContext(ctx) << "," << imsi << ",end_ok," << cellId << "," << cellId << "\n";
}

int main(int argc, char* argv[])
{
    // ---- parametros ----
    uint32_t scenario = 0;            // 0 = baseline (learning switch), 1 = SDN (prioridade + meter)
    double simTime = 36.0;            // s
    uint32_t nVideo = 8;              // UEs de video (metade video low, metade video high)
    uint32_t nBg = 10;                // UEs com trafego concorrente
    double frequency = 28e9;          // Hz (FR2)
    double bandwidth = 100e6;         // Hz
    uint32_t numerology = 3;          // 120 kHz
    double gnbTxPower = 30.0;         // dBm
    double ueTxPower = 23.0;          // dBm
    double isd = 100.0;               // distancia entre gNBs [m]
    double speedMin = 5.0, speedMax = 10.0;   // m/s
    double hyst = 1.0;                // histerese A3 [dB]
    double tttMs = 40.0;              // time-to-trigger [ms]
    double bhRateMbps = 150.0;        // gargalo do backhaul (switch -> PGW) [Mb/s]
    double bgRateMbps = 20.0;         // taxa de pico (ON) de cada UE concorrente [Mb/s]
    double bgMeterMbps = 80.0;        // meter do SDN sobre o trafego concorrente agregado [Mb/s]
    uint32_t meterBurstKb = 200;      // burst do meter [kb]; 0 = sem campo burst
    uint32_t rlcBufBytes = 256 * 1024;  // buffer RLC por UE [bytes]
    uint32_t queuePkts = 500;         // tamanho das filas do switch [pacotes]
    uint32_t payload = 1014;          // payload EvalVid
    double beamPeriodMs = 20.0;       // periodicidade do beamforming
    bool blockage = false;            // modelo de bloqueio 3GPP
    bool disableHo = false;           // controle: sem handover
    std::string tddPattern = "DL|DL|DL|F|UL|DL|DL|DL|F|UL|";
    std::string videoDir = "work/video";
    std::string outDir = "work/out/test";

    CommandLine cmd(__FILE__);
    cmd.AddValue("scenario", "0=baseline, 1=SDN", scenario);
    cmd.AddValue("simTime", "Duracao [s]", simTime);
    cmd.AddValue("nVideo", "UEs de video", nVideo);
    cmd.AddValue("nBg", "UEs de trafego concorrente", nBg);
    cmd.AddValue("frequency", "Frequencia [Hz]", frequency);
    cmd.AddValue("bandwidth", "Banda [Hz]", bandwidth);
    cmd.AddValue("numerology", "Numerologia", numerology);
    cmd.AddValue("txPower", "Potencia dos gNBs [dBm]", gnbTxPower);
    cmd.AddValue("ueTxPower", "Potencia dos UEs [dBm]", ueTxPower);
    cmd.AddValue("isd", "Distancia entre gNBs [m]", isd);
    cmd.AddValue("speedMin", "Velocidade minima [m/s]", speedMin);
    cmd.AddValue("speedMax", "Velocidade maxima [m/s]", speedMax);
    cmd.AddValue("hyst", "Histerese A3 [dB]", hyst);
    cmd.AddValue("ttt", "TimeToTrigger A3 [ms]", tttMs);
    cmd.AddValue("bhRate", "Gargalo do backhaul [Mb/s]", bhRateMbps);
    cmd.AddValue("bgRate", "Taxa ON de cada UE concorrente [Mb/s]", bgRateMbps);
    cmd.AddValue("bgMeter", "Meter SDN do trafego concorrente [Mb/s]", bgMeterMbps);
    cmd.AddValue("meterBurst", "Burst do meter SDN [kb]", meterBurstKb);
    cmd.AddValue("rlcBuf", "Buffer RLC por UE [bytes]", rlcBufBytes);
    cmd.AddValue("queue", "Fila do switch [pacotes]", queuePkts);
    cmd.AddValue("beamPeriod", "Periodicidade do beamforming [ms]", beamPeriodMs);
    cmd.AddValue("blockage", "Habilita bloqueio 3GPP", blockage);
    cmd.AddValue("disableHo", "Desliga handover (controle)", disableHo);
    cmd.AddValue("pattern", "Padrao TDD", tddPattern);
    cmd.AddValue("videoDir", "Diretorio com st_v_low/st_v_high", videoDir);
    cmd.AddValue("outDir", "Diretorio de saida", outDir);
    cmd.Parse(argc, argv);

    mkdir(outDir.c_str(), 0755);
    const uint32_t nGnb = 6;
    const uint32_t nUe = nVideo + nBg;

    Config::SetDefault("ns3::DropTailQueue<Packet>::MaxSize",
                       QueueSizeValue(QueueSize(QueueSizeUnit::PACKETS, queuePkts)));
    Config::SetDefault("ns3::OFSwitch13PriorityQueue::NumQueues", UintegerValue(2));
    // O meter do ofsoftswitch13 recarrega tokens a cada TimeoutInterval (padrao 100 ms) e limita
    // o balde a 'burst'; com 100 ms, um burst pequeno estrangula a taxa. Usa 1 ms.
    Config::SetDefault("ns3::OFSwitch13Device::TimeoutInterval", TimeValue(MilliSeconds(1)));
    Config::SetDefault("ns3::TcpSocket::SegmentSize", UintegerValue(1400));
    // Buffer RLC por UE: o padrao (10 MB) gera bufferbloat extremo e torna cada handover
    // (encaminhamento X2 do buffer) caro; usa 256 KB.
    Config::SetDefault("ns3::NrRlcUm::MaxTxBufferSize", UintegerValue(rlcBufBytes));
    Config::SetDefault("ns3::NrRlcAm::MaxTxBufferSize", UintegerValue(rlcBufBytes));
    if (blockage)
    {
        Config::SetDefault("ns3::ThreeGppChannelModel::Blockage", BooleanValue(true));
    }

    // ================= nos e mobilidade =================
    NodeContainer gnbNodes, ueNodes;
    gnbNodes.Create(nGnb);
    ueNodes.Create(nUe);
    for (uint32_t i = 0; i < nUe; ++i) g_nodeToUe[ueNodes.Get(i)->GetId()] = i;

    // gNBs em grade 3x2 (altura 10 m)
    Ptr<ListPositionAllocator> gnbPos = CreateObject<ListPositionAllocator>();
    for (uint32_t r = 0; r < 2; ++r)
        for (uint32_t c = 0; c < 3; ++c) gnbPos->Add(Vector(c * isd, r * isd, 10.0));
    MobilityHelper gnbMob;
    gnbMob.SetMobilityModel("ns3::ConstantPositionMobilityModel");
    gnbMob.SetPositionAllocator(gnbPos);
    gnbMob.Install(gnbNodes);

    // UEs: RandomWaypoint na area que cobre as 6 celulas (altura 1.5 m)
    std::ostringstream xr, yr;
    xr << "ns3::UniformRandomVariable[Min=" << -0.1 * isd << "|Max=" << 2.1 * isd << "]";
    yr << "ns3::UniformRandomVariable[Min=" << -0.1 * isd << "|Max=" << 1.1 * isd << "]";
    ObjectFactory posFactory;
    posFactory.SetTypeId("ns3::RandomBoxPositionAllocator");
    posFactory.Set("X", StringValue(xr.str()));
    posFactory.Set("Y", StringValue(yr.str()));
    posFactory.Set("Z", StringValue("ns3::ConstantRandomVariable[Constant=1.5]"));
    Ptr<PositionAllocator> uePos = posFactory.Create<PositionAllocator>();
    MobilityHelper ueMob;
    std::ostringstream sp;
    sp << "ns3::UniformRandomVariable[Min=" << speedMin << "|Max=" << speedMax << "]";
    ueMob.SetMobilityModel("ns3::RandomWaypointMobilityModel", "Speed", StringValue(sp.str()),
                           "Pause", StringValue("ns3::ConstantRandomVariable[Constant=0.0]"),
                           "PositionAllocator", PointerValue(uePos));
    ueMob.SetPositionAllocator(uePos);
    ueMob.Install(ueNodes);
    ueMob.AssignStreams(ueNodes, 100);
    uePos->AssignStreams(100 + nUe);

    // ================= 5G (nr) =================
    Ptr<NrPointToPointEpcHelper> epcHelper = CreateObject<NrPointToPointEpcHelper>();
    Ptr<IdealBeamformingHelper> bfHelper = CreateObject<IdealBeamformingHelper>();
    Ptr<NrHelper> nrHelper = CreateObject<NrHelper>();
    nrHelper->SetBeamformingHelper(bfHelper);
    nrHelper->SetEpcHelper(epcHelper);
    bfHelper->SetAttribute("BeamformingPeriodicity", TimeValue(MilliSeconds(beamPeriodMs)));
    bfHelper->SetAttribute("BeamformingMethod", TypeIdValue(DirectPathBeamforming::GetTypeId()));

    if (!disableHo)
    {
        nrHelper->SetHandoverAlgorithmType("ns3::NrA3RsrpHandoverAlgorithm");
        nrHelper->SetHandoverAlgorithmAttribute("Hysteresis", DoubleValue(hyst));
        nrHelper->SetHandoverAlgorithmAttribute("TimeToTrigger", TimeValue(MilliSeconds(tttMs)));
    }
    else
    {
        nrHelper->SetHandoverAlgorithmType("ns3::NrNoOpHandoverAlgorithm");
    }

    CcBwpCreator ccBwpCreator;
    CcBwpCreator::SimpleOperationBandConf bandConf(frequency, bandwidth, 1);
    OperationBandInfo band = ccBwpCreator.CreateOperationBandContiguousCc(bandConf);
    Ptr<NrChannelHelper> channelHelper = CreateObject<NrChannelHelper>();
    channelHelper->ConfigureFactories("UMi", "Default", "ThreeGpp");
    // atualiza LOS/NLOS com a mobilidade (a cada 100 ms)
    channelHelper->SetChannelConditionModelAttribute("UpdatePeriod", TimeValue(MilliSeconds(100)));
    channelHelper->AssignChannelsToBands({band});
    BandwidthPartInfoPtrVector allBwps = CcBwpCreator::GetAllBwps({band});

    nrHelper->SetUeAntennaAttribute("NumRows", UintegerValue(2));
    nrHelper->SetUeAntennaAttribute("NumColumns", UintegerValue(2));
    nrHelper->SetUeAntennaAttribute("AntennaElement",
                                    PointerValue(CreateObject<IsotropicAntennaModel>()));
    nrHelper->SetGnbAntennaAttribute("NumRows", UintegerValue(4));
    nrHelper->SetGnbAntennaAttribute("NumColumns", UintegerValue(4));
    nrHelper->SetGnbAntennaAttribute("AntennaElement",
                                     PointerValue(CreateObject<IsotropicAntennaModel>()));
    nrHelper->SetGnbPhyAttribute("TxPower", DoubleValue(gnbTxPower));
    nrHelper->SetUePhyAttribute("TxPower", DoubleValue(ueTxPower));
    nrHelper->SetGnbPhyAttribute("Pattern", StringValue(tddPattern));

    NetDeviceContainer gnbDevs = nrHelper->InstallGnbDevice(gnbNodes, allBwps);
    NetDeviceContainer ueDevs = nrHelper->InstallUeDevice(ueNodes, allBwps);
    // numerologia definida no PHY ja instalado (padrao dos exemplos oficiais do nr)
    for (uint32_t i = 0; i < gnbDevs.GetN(); ++i)
        nrHelper->GetGnbPhy(gnbDevs.Get(i), 0)->SetAttribute("Numerology", UintegerValue(numerology));
    int64_t stream = 1;
    stream += nrHelper->AssignStreams(gnbDevs, stream);
    stream += nrHelper->AssignStreams(ueDevs, stream);
    for (auto it = gnbDevs.Begin(); it != gnbDevs.End(); ++it)
        DynamicCast<NrGnbNetDevice>(*it)->UpdateConfig();
    for (auto it = ueDevs.Begin(); it != ueDevs.End(); ++it)
        DynamicCast<NrUeNetDevice>(*it)->UpdateConfig();

    // ================= nucleo + rede SGi com SDN =================
    Ptr<Node> pgw = epcHelper->GetPgwNode();
    NodeContainer remoteHostContainer;
    remoteHostContainer.Create(1);
    Ptr<Node> remoteHost = remoteHostContainer.Get(0);
    InternetStackHelper internet;
    internet.Install(remoteHostContainer);

    Ptr<Node> switchNode = CreateObject<Node>();
    Ptr<Node> controllerNode = CreateObject<Node>();

    CsmaHelper csmaBh;   // PGW <-> switch: gargalo do backhaul
    csmaBh.SetChannelAttribute("DataRate", DataRateValue(DataRate(bhRateMbps * 1e6)));
    // ATENCAO: o CsmaChannel do ns-3 e stop-and-wait (espera tx + atraso de propagacao a cada
    // quadro). Com 1 ms de atraso o enlace saturava em ~7 Mb/s qualquer que fosse a taxa.
    csmaBh.SetChannelAttribute("Delay", TimeValue(MicroSeconds(1)));
    CsmaHelper csmaSrv;  // switch <-> servidor
    csmaSrv.SetChannelAttribute("DataRate", DataRateValue(DataRate("1Gb/s")));
    csmaSrv.SetChannelAttribute("Delay", TimeValue(MicroSeconds(1)));
    NetDeviceContainer link1 = csmaBh.Install(NodeContainer(pgw, switchNode));          // porta 1 do switch
    NetDeviceContainer link2 = csmaSrv.Install(NodeContainer(switchNode, remoteHost));  // porta 2 do switch

    Ptr<OFSwitch13InternalHelper> of13Helper = CreateObject<OFSwitch13InternalHelper>();
    Ptr<OFSwitch13LearningController> baseCtrl;
    Ptr<VideoQosController> sdnCtrl;
    std::vector<uint16_t> videoPorts;
    for (uint32_t i = 0; i < nVideo; ++i) videoPorts.push_back(5000 + i);
    if (scenario == 0)
    {
        baseCtrl = CreateObject<OFSwitch13LearningController>();
        of13Helper->InstallController(controllerNode, baseCtrl);
    }
    else
    {
        sdnCtrl = CreateObject<VideoQosController>();
        sdnCtrl->Configure(videoPorts, static_cast<uint32_t>(bgMeterMbps * 1000), meterBurstKb);
        of13Helper->InstallController(controllerNode, sdnCtrl);
    }
    NetDeviceContainer switchPorts;
    switchPorts.Add(link1.Get(1));
    switchPorts.Add(link2.Get(0));
    of13Helper->InstallSwitch(switchNode, switchPorts);
    of13Helper->CreateOpenFlowChannels();

    Ipv4AddressHelper ipv4h;
    ipv4h.SetBase("10.1.0.0", "255.255.0.0");
    NetDeviceContainer sgiHosts;
    sgiHosts.Add(link1.Get(0));
    sgiHosts.Add(link2.Get(1));
    Ipv4InterfaceContainer sgiIfaces = ipv4h.Assign(sgiHosts);
    Ipv4Address pgwAddr = sgiIfaces.GetAddress(0);
    Ipv4Address serverAddr = sgiIfaces.GetAddress(1);

    Ipv4StaticRoutingHelper srh;
    Ptr<Ipv4StaticRouting> rhRouting = srh.GetStaticRouting(remoteHost->GetObject<Ipv4>());
    rhRouting->AddNetworkRouteTo(Ipv4Address("7.0.0.0"), Ipv4Mask("255.0.0.0"), pgwAddr, 1);

    internet.Install(ueNodes);
    Ipv4InterfaceContainer ueIfaces = epcHelper->AssignUeIpv4Address(NetDeviceContainer(ueDevs));
    for (uint32_t i = 0; i < nUe; ++i)
    {
        Ptr<Ipv4StaticRouting> r = srh.GetStaticRouting(ueNodes.Get(i)->GetObject<Ipv4>());
        r->SetDefaultRoute(epcHelper->GetUeDefaultGatewayAddress(), 1);
    }
    nrHelper->AttachToClosestGnb(ueDevs, gnbDevs);
    nrHelper->AddX2Interface(gnbNodes);

    // ================= aplicacoes =================
    std::vector<std::string> sdFiles, rdFiles;
    for (uint32_t i = 0; i < nVideo; ++i)
    {
        std::string st = videoDir + (i % 2 == 0 ? "/st_v_low" : "/st_v_high");
        std::string sd = outDir + "/sd_ue" + std::to_string(i);
        std::string rd = outDir + "/rd_ue" + std::to_string(i);
        EvalvidServerHelper server(5000 + i);
        server.SetAttribute("SenderTraceFilename", StringValue(st));
        server.SetAttribute("SenderDumpFilename", StringValue(sd));
        server.SetAttribute("PacketPayload", UintegerValue(payload));
        ApplicationContainer sa = server.Install(remoteHost);
        sa.Start(Seconds(1.0));
        sa.Stop(Seconds(simTime));
        EvalvidClientHelper client(serverAddr, 5000 + i);
        client.SetAttribute("ReceiverDumpFilename", StringValue(rd));
        ApplicationContainer ca = client.Install(ueNodes.Get(i));
        ca.Start(Seconds(2.0 + 0.05 * i));
        ca.Stop(Seconds(simTime));
    }
    // trafego concorrente: UDP ON/OFF exponencial (media 0,5 s) servidor -> UE
    int64_t appStream = 5000;
    for (uint32_t j = 0; j < nBg; ++j)
    {
        uint32_t ue = nVideo + j;
        uint16_t port = 9000 + j;
        OnOffHelper onoff("ns3::UdpSocketFactory", InetSocketAddress(ueIfaces.GetAddress(ue), port));
        onoff.SetAttribute("DataRate", DataRateValue(DataRate(bgRateMbps * 1e6)));
        onoff.SetAttribute("PacketSize", UintegerValue(1400));
        onoff.SetAttribute("OnTime", StringValue("ns3::ExponentialRandomVariable[Mean=0.5]"));
        onoff.SetAttribute("OffTime", StringValue("ns3::ExponentialRandomVariable[Mean=0.5]"));
        ApplicationContainer a = onoff.Install(remoteHost);
        appStream += onoff.AssignStreams(NodeContainer(remoteHost), appStream);
        // comeca depois dos pedidos de video (2,0-2,5 s): o CSMA e half-duplex e o DL
        // saturado atrasaria o uplink dos pedidos
        a.Start(Seconds(3.0));
        a.Stop(Seconds(simTime));
        PacketSinkHelper sink("ns3::UdpSocketFactory",
                              InetSocketAddress(Ipv4Address::GetAny(), port));
        sink.Install(ueNodes.Get(ue)).Start(Seconds(0.5));
    }

    // ================= tracos =================
    g_radio.assign(nUe, std::vector<RadioBin>(static_cast<size_t>(simTime / kBin) + 2));
    g_hoFile.open(outDir + "/ho.csv");
    g_hoFile << "time,ue,imsi,event,cell,target\n";
    for (uint32_t i = 0; i < nUe; ++i)
    {
        std::string ctx = "/NodeList/" + std::to_string(ueNodes.Get(i)->GetId()) + "/";
        Ptr<NrUePhy> phy = nrHelper->GetUePhy(ueDevs.Get(i), 0);
        phy->TraceConnect("DlDataSinr", ctx, MakeCallback(&OnSinr));
        phy->TraceConnect("ReportUeMeasurements", ctx, MakeCallback(&OnMeas));
        phy->TraceConnect("CqiFeedbackTrace", ctx, MakeCallback(&OnCqi));
        Ptr<NrUeRrc> rrc = DynamicCast<NrUeNetDevice>(ueDevs.Get(i))->GetRrc();
        rrc->TraceConnect("HandoverStart", ctx, MakeCallback(&OnHoStart));
        rrc->TraceConnect("HandoverEndOk", ctx, MakeCallback(&OnHoEnd));
    }

    // contadores de diagnostico nos enlaces CSMA do backhaul
    struct DevProbe { const char* name; Ptr<NetDevice> dev; };
    std::vector<DevProbe> probes = {{"srv", link2.Get(1)}, {"swPortSrv", link2.Get(0)},
                                    {"swPortPgw", link1.Get(1)}, {"pgwSgi", link1.Get(0)}};
    for (auto& p : probes)
    {
        for (const char* tr : {"MacTx", "MacTxDrop", "PhyTxEnd", "PhyTxDrop", "PhyRxEnd"})
        {
            p.dev->TraceConnectWithoutContext(
                tr, MakeBoundCallback(&CountPkt, std::string(p.name) + "." + tr));
        }
    }

    FlowMonitorHelper fmHelper;
    Ptr<FlowMonitor> monitor = fmHelper.InstallAll();

    Simulator::Stop(Seconds(simTime));
    Simulator::Run();

    // ================= saidas =================
    monitor->CheckForLostPackets();
    Ptr<Ipv4FlowClassifier> cls = DynamicCast<Ipv4FlowClassifier>(fmHelper.GetClassifier());
    std::ofstream fl(outDir + "/flows.csv");
    fl << "src,sport,dst,dport,proto,txPkts,rxPkts,lostPkts,txBytes,rxBytes,delaySum,jitterSum,"
          "firstTx,lastRx\n";
    for (const auto& kv : monitor->GetFlowStats())
    {
        Ipv4FlowClassifier::FiveTuple t = cls->FindFlow(kv.first);
        const FlowMonitor::FlowStats& s = kv.second;
        fl << t.sourceAddress << "," << t.sourcePort << "," << t.destinationAddress << ","
           << t.destinationPort << "," << (int)t.protocol << "," << s.txPackets << ","
           << s.rxPackets << "," << s.lostPackets << "," << s.txBytes << "," << s.rxBytes << ","
           << s.delaySum.GetSeconds() << "," << s.jitterSum.GetSeconds() << ","
           << s.timeFirstTxPacket.GetSeconds() << "," << s.timeLastRxPacket.GetSeconds() << "\n";
    }
    std::ofstream rf(outDir + "/radio.csv");
    rf << "ue,t,sinr_db,rsrp_dbm,rsrq_db,mcs,cell\n";
    for (uint32_t u = 0; u < nUe; ++u)
        for (size_t b = 0; b < g_radio[u].size(); ++b)
        {
            const RadioBin& r = g_radio[u][b];
            if (r.sinrN == 0 && r.rsrpN == 0) continue;
            rf << u << "," << b * kBin << ","
               << (r.sinrN ? r.sinrSum / r.sinrN : NAN) << ","
               << (r.rsrpN ? r.rsrpSum / r.rsrpN : NAN) << ","
               << (r.rsrpN ? r.rsrqSum / r.rsrpN : NAN) << ","
               << (r.mcsN ? r.mcsSum / r.mcsN : NAN) << "," << r.cell << "\n";
        }
    std::ofstream sm(outDir + "/summary.txt");
    sm << "scenario=" << scenario << "\nseed=" << RngSeedManager::GetRun() << "\nsimTime=" << simTime
       << "\nnVideo=" << nVideo << "\nnBg=" << nBg << "\nhyst=" << hyst << "\nttt=" << tttMs
       << "\nspeed=" << speedMin << "-" << speedMax << "\nbhRate=" << bhRateMbps
       << "\nbgRate=" << bgRateMbps << "\nbgMeter=" << bgMeterMbps << "\nhandovers=" << g_hoCount
       << "\nfrequency=" << frequency << "\nblockage=" << blockage << "\ndisableHo=" << disableHo
       << "\n";
    std::ofstream dg(outDir + "/diag.txt");
    for (auto& kv : g_cnt) dg << kv.first << "=" << kv.second << "\n";
    std::cout << "OK scenario=" << scenario << " seed=" << RngSeedManager::GetRun()
              << " handovers=" << g_hoCount << std::endl;
    g_hoFile.close();
    Simulator::Destroy();
    return 0;
}
