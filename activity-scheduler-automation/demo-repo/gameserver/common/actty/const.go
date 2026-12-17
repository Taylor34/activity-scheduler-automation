package actty

// DEMO：範例用的虛構常數檔。產生器用正規式讀「名稱 = 數字 // 註解」與 act[...]／rank[...] 兩種寫法。

// 活动类型
const (
	GeneralAct1    = 1001  // 小游戏A
	GeneralAct2    = 1002  // 小游戏B
	LimitTask      = 2001  // 限时任务
	RechargeReward = 3001  // 充值任务
	CashShop       = 4001  // 现金礼包商城
	IngotShop      = 5001  // 元宝商城
	RankScore      = 8001  // 积分冲榜（不读 func_id）
	RankBanquet    = 8009  // 宴会积分冲榜（要查表）
	NewSevenDay    = 26001 // 新七日（无对照表）
	ActivityGacha  = 41001 // 限时招募
	Streaming      = 42001 // 直播活动
)

// 榜单类型
const (
	RankSelfServer  = 1 // 本服个人榜
	RankCrossServer = 2 // 跨服个人榜
)

// 跨服范围
const (
	SingleServer = 1 // 单服活动
	DoubleServer = 2 // 双服活动
	MultiServer  = 3 // 多服活动
)

func ReturnActMap() map[int32]string {
	act := map[int32]string{}
	act[GeneralAct1] = "小游戏A"
	act[GeneralAct2] = "小游戏B"
	act[LimitTask] = "限时任务"
	act[RechargeReward] = "充值任务"
	act[CashShop] = "现金礼包商城"
	act[IngotShop] = "元宝商城"
	act[RankScore] = "积分冲榜"
	act[RankBanquet] = "宴会积分冲榜"
	act[NewSevenDay] = "新七日活动"
	act[ActivityGacha] = "限时招募"
	act[Streaming] = "直播活动"
	return act
}

func ReturnRankMap() map[int32]string {
	rank := map[int32]string{}
	rank[RankSelfServer] = "本服个人榜"
	rank[RankCrossServer] = "跨服个人榜"
	return rank
}
