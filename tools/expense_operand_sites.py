"""ECO-21. Check the inlined expense fields and natural return sites without a launch."""
from argparse import ArgumentParser
import json
from pathlib import Path

from campaign.config import check
from tools import design_sites, invoice_sites
from tools.opportunity_sites import _Metadata


def verify(game):
    s = design_sites._Sites(game)
    m = _Metadata(s,(game/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    invoice_sites._data(s,game)
    invoice_sites._payment(s)
    fields = {
        "shipyard":0x7c, "shipyardBuildMonthTotal":0x84, "shipyardTotalBuildAmount":0x88,
        "techBudget":0x8c, "trainingBudget":0x94, "transportCapacity":0x98,
        "transportCapacityBudget":0x9c, "LossTrIncome":0xf4,
    }
    m.fields("Player",**fields)
    method = invoice_sites.EX
    for pos,name in ((72,"techBudget"),(133,"transportCapacity"),(242,"LossTrIncome"),
                     (266,"trainingBudget"),(372,"shipyardBuildMonthTotal"),(389,"shipyard"),
                     (417,"shipyardTotalBuildAmount"),(451,"shipyardBuildMonthTotal"),
                     (638,"transportCapacity"),(761,"transportCapacityBudget")):
        s.memory(method,pos,"rdi",fields[name])
    # The research allocation is returned by the nested Budget call. The
    # shortage branch specifically supplies false to NavalBudgetPercent.
    s.exact(method,{
                    85:"movaps xmm6, xmm0",209:"xor edx, edx",214:"movaps xmm13, xmm0",
                    279:"movaps xmm6, xmm0",629:"movaps xmm11, xmm0",646:"movaps xmm12, xmm0",
                    704:"movaps xmm2, xmm0",749:"movaps xmm2, xmm0"})
    s.branch(method,194,"jmp",256)
    # These repeated annual and state returns occupy different registers and
    # feed different parts of the fee. Keep that distinction in the trace.
    role_sites = dict(research_annual=88,loss_annual=201,loss_naval_percent=218,
                      training_max=261,training_state=282,fee_base_annual=610,
                      fee_weight_annual=684,fee_state=725)
    check(all(s.at(method,pos).mnemonic=="call" for pos in role_sites.values()),"Changed expense read position")
    return dict(build=20510515,fields_verified=m.field_count,typed_return_sites=len(role_sites),
                site_roles=role_sites,calls_checked=s.calls,branch_checks=s.branches,
                parameters_verified=["shipyard_dev_cost","tr_capacity_cost"])


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--game",type=Path,required=True)
    print(json.dumps(verify(cli.parse_args().game),indent=2,allow_nan=False))
